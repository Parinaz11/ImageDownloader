"""Fetching, image discovery and saving. No UI code lives here."""
import email
import io
import os
import re
import shutil
import stat
import sys
from email import policy
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from PIL import Image, ImageOps
import resvg_py

try:  # Optional: makes the connection itself look like Chrome's.
    from curl_cffi import requests as browser_requests
except ImportError:
    browser_requests = None

MAX_BYTES = 40 * 1024 * 1024
IMAGE_EXT = ('.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp', '.avif', '.tif', '.tiff')
USER_AGENT = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/140.0 Safari/537.36')
PAGE_ACCEPT = 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8'
IMAGE_ACCEPT = 'image/avif,image/webp,image/apng,image/*,*/*;q=0.8'


class Blocked(Exception):
    """The website refused the request."""


def valid_url(url):
    try:
        p = urlparse(url)
    except ValueError:
        return False
    return p.scheme in ('http', 'https') and bool(p.netloc)


# ---------------------------------------------------------------- network

class Fetcher:
    def __init__(self, stop):
        self.stop = stop
        self.browser = browser_requests.Session(impersonate='chrome') if browser_requests else None
        self.plain = requests.Session()
        self.plain.headers.update({'User-Agent': USER_AGENT, 'Accept-Language': 'en-GB,en;q=0.9'})

    def close(self):
        for session in (self.browser, self.plain):
            if session:
                session.close()

    def get(self, url, referer=None):
        """Return (bytes, final_url, content_type)."""
        headers = {'Accept': IMAGE_ACCEPT if referer else PAGE_ACCEPT}
        if referer:
            a, b = urlparse(url), urlparse(referer)
            headers['Referer'] = referer if a.netloc == b.netloc else f'{b.scheme}://{b.netloc}/'
        sessions = [s for s in (self.browser, self.plain) if s]
        error = None
        for session in sessions:
            try:
                return self._get_with_retry(session, url, headers)
            except (InterruptedError, ValueError):
                raise
            except Exception as e:  # Try the other client before giving up.
                error = error if isinstance(error, Blocked) else e
        raise error

    def _get_with_retry(self, session, url, headers):
        for attempt in range(3):
            if self.stop.is_set():
                raise InterruptedError('Cancelled')
            r = session.get(url, headers=headers, stream=True, timeout=25)
            try:
                if r.status_code in (429, 503) and attempt < 2:
                    wait = r.headers.get('Retry-After', '')
                    delay = min(int(wait), 30) if wait.isdigit() else 2 * (attempt + 1)
                    if self.stop.wait(delay):
                        raise InterruptedError('Cancelled')
                    continue
                if r.status_code in (401, 403, 429, 503):
                    raise Blocked(f'The website refused the request (HTTP {r.status_code})')
                r.raise_for_status()
                data = bytearray()
                for chunk in r.iter_content(chunk_size=65536):
                    if self.stop.is_set():
                        raise InterruptedError('Cancelled')
                    data.extend(chunk)
                    if len(data) > MAX_BYTES:
                        raise ValueError('File exceeds the 40 MB limit')
                return bytes(data), str(r.url), r.headers.get('Content-Type', '').lower()
            finally:
                r.close()


# ---------------------------------------------------------------- discovery

def best_from_srcset(srcset):
    """Largest entry of a srcset. URLs may themselves contain commas."""
    options = []
    for m in re.finditer(r'\s*(\S+?)(?:\s+(\d+(?:\.\d+)?)[wxh])?\s*(?:,(?=\s|$)|,(?=https?:|/)|$)', srcset):
        options.append((float(m.group(2) or 1), m.group(1).strip(',')))
    return max(options, key=lambda o: o[0])[1] if options else None


def element_refs(tag):
    """All references for one <img>, best first."""
    refs = []
    picture = tag.parent if tag.parent and tag.parent.name == 'picture' else None
    nodes = [tag] + (picture.find_all('source') if picture else [])
    for node in nodes:
        srcset = node.get('data-srcset') or node.get('data-lazy-srcset') or node.get('srcset')
        if srcset:
            refs.append(best_from_srcset(srcset))
    for attr in ('data-src', 'data-original', 'data-lazy-src', 'src'):
        refs.append(tag.get(attr))
    return refs


def page_refs(soup):
    """Groups of alternative references, one group per picture on the page."""
    for tag in soup.find_all(['img', 'a', 'meta']) + soup.find_all(style=True):
        if tag.name == 'img':
            yield element_refs(tag)
        elif tag.name == 'a':
            href = tag.get('href', '')
            # A thumbnail linking to its full image is already covered by the <img>.
            if not tag.find('img') and urlparse(href).path.lower().endswith(IMAGE_EXT):
                yield [href]
        elif tag.name == 'meta':
            if (tag.get('property') or tag.get('name')) in ('og:image', 'twitter:image'):
                yield [tag.get('content')]
        if tag.get('style'):
            for ref in re.findall(r'url\(\s*[\'"]?([^\'")]+)', tag['style']):
                yield [ref]


def candidates(data, base, local=None):
    """Return a list of images; each is a list of sources to try in order.

    `local(ref)` may map a reference to a file that came with a saved page.
    """
    soup = BeautifulSoup(data, 'html.parser')
    tag = soup.find('base', href=True)
    if tag:
        base = urljoin(base or '', tag['href'])
    found, seen = [], set()
    for refs in page_refs(soup):
        here, web = [], []
        for ref in refs:
            ref = (ref or '').strip()
            if not ref or ref.startswith('data:'):
                continue
            url = urljoin(base, ref) if base else ref
            hit = local(ref, url) if local else None
            if hit is not None:
                here.append(hit)
            if valid_url(url):
                web.append(url)
        sources = list(dict.fromkeys(here + web))  # saved copies first
        if sources and sources[0] not in seen:
            found.append(sources)
            seen.add(sources[0])
    return found


# ---------------------------------------------------------------- saved pages

def saved_page_url(data):
    """The address the browser recorded inside a saved page, if any."""
    m = re.search(rb'<!--\s*saved from url=\(\d+\)(\S+?)\s*-->', data[:4000])
    if m and valid_url(m.group(1).decode('utf-8', 'ignore')):
        return m.group(1).decode('utf-8', 'ignore')
    soup = BeautifulSoup(data, 'html.parser')
    for name, attr, extra in (('link', 'href', {'rel': 'canonical'}), ('meta', 'content', {'property': 'og:url'})):
        tag = soup.find(name, attrs=extra)
        if tag and valid_url(tag.get(attr, '')):
            return tag[attr]
    return ''


def load_saved_page(path, original_url=''):
    """Return (image list, page URL) for a .html or .mhtml file.

    Sources are web URLs, Paths inside the page's folder, or (name, bytes).
    """
    path = Path(path).resolve()
    if path.stat().st_size > 4 * MAX_BYTES:
        raise ValueError('Saved page is too large')
    raw = path.read_bytes()

    if path.suffix.lower() in ('.mht', '.mhtml'):
        message = email.message_from_bytes(raw, policy=policy.default)
        html, base, parts = None, '', {}
        for part in message.walk():
            if part.is_multipart():
                continue
            location = str(part.get('Content-Location', ''))
            payload = part.get_payload(decode=True)
            if html is None and part.get_content_type() == 'text/html':
                html, base = payload, location
            elif part.get_content_maintype() == 'image' and location:
                parts[location] = (location, payload)
        if html is None:
            raise ValueError('No web page found inside this file')
        base = original_url or base
        return candidates(html, base, lambda ref, url: parts.get(url) or parts.get(ref)), base

    base = original_url or saved_page_url(raw)
    root = path.parent

    def local(ref, _url):
        # Only relative paths, and only inside the page's own folder.
        clean = unquote(ref.split('?')[0].split('#')[0])
        if not clean or ':' in clean or clean.startswith(('/', '\\')):
            return None
        try:
            target = (root / clean).resolve()
            return target if target.is_relative_to(root) and target.is_file() else None
        except (OSError, ValueError):
            return None

    return candidates(raw, base, local), base


# ---------------------------------------------------------------- saving

def is_svg(data):
    head = data[:4000].lstrip(b'\xef\xbb\xbf \t\r\n').lower()
    return head.startswith(b'<') and b'<svg' in head and b'<html' not in head


def render_svg(data, width):
    """Draw an SVG straight at the output width, so it stays sharp."""
    text = data.decode('utf-8-sig', 'replace')
    png = bytes(resvg_py.svg_to_bytes(svg_string=text, width=width))
    with Image.open(io.BytesIO(png)) as image:
        return image.convert('RGBA')


def open_image(data, width):
    """Decode and normalise. Returns None for tracking pixels and placeholders."""
    if is_svg(data):
        return render_svg(data, width)
    with Image.open(io.BytesIO(data)) as original:
        image = ImageOps.exif_transpose(original)
        if min(image.size) <= 2:
            return None
        if image.mode not in ('RGB', 'RGBA', 'L', 'LA'):
            # Palette images resize badly and CMYK cannot be saved as PNG.
            has_alpha = 'transparency' in image.info or image.mode.endswith(('A', 'a'))
            image = image.convert('RGBA' if has_alpha else 'RGB')
        image.load()
        return image.copy()


def save_image(image, name, folder, width, fmt, index):
    w, h = image.size
    height = max(1, round(h * width / w))
    if width * height > 80_000_000:
        raise ValueError('Resized image exceeds 80 megapixels')
    resized = image.resize((width, height), Image.Resampling.LANCZOS)
    ext = {'PNG': '.png', 'JPEG': '.jpg', 'WEBP': '.webp'}[fmt]
    stem = Path(unquote(urlparse(name).path)).stem
    stem = 'img_' + (re.sub(r'[^\w.-]+', '_', stem).strip(' ._')[:100] or str(index))
    path, n = folder / (stem + ext), 1
    while path.exists():
        path, n = folder / f'{stem}_{n}{ext}', n + 1
    if fmt == 'JPEG':
        rgba = resized.convert('RGBA')
        bg = Image.new('RGB', resized.size, 'white')
        bg.paste(rgba, mask=rgba.getchannel('A'))
        bg.save(path, 'JPEG', quality=95, optimize=True)
    else:
        resized.save(path, fmt)
    return path.name, (w, h), (width, height)


# ---------------------------------------------------------------- folders

def unsafe_to_clear(folder, source_file=None):
    """Return why this folder must not be emptied, or None."""
    target = Path(folder).resolve()
    home = Path.home().resolve()
    keep = [home, Path.cwd().resolve(), Path(__file__).resolve().parent]
    if getattr(sys, 'frozen', False):
        keep.append(Path(sys.executable).resolve())
    if source_file:
        keep.append(Path(source_file).resolve())
    for root in [home] + [p for p in home.glob('OneDrive*') if p.is_dir()]:
        keep.append(root)
        keep += [root / n for n in ('Desktop', 'Documents', 'Downloads', 'Pictures', 'Music', 'Videos')]
    if target == Path(target.anchor):
        return 'A whole drive cannot be cleared.'
    for p in keep:
        if target == p or target in p.parents:
            return f'Clearing it would delete or affect:\n{p}'
    return None


def clear_folder(folder):
    for item in Path(folder).iterdir():
        info = item.lstat()
        # Windows junctions: remove the link, never what it points to.
        is_junction = getattr(info, 'st_file_attributes', 0) & 0x400 and stat.S_ISDIR(info.st_mode)
        if is_junction:
            os.rmdir(item)
        elif stat.S_ISDIR(info.st_mode):
            shutil.rmtree(item)
        else:
            item.unlink()


def open_folder(folder):
    """Open a folder in Explorer.

    The trailing separator matters: without it, Windows can run
    ImageDownloader.exe when asked to open a folder named ImageDownloader
    that sits beside it.
    """
    os.startfile(os.path.join(str(Path(folder).resolve()), ''))


# ---------------------------------------------------------------- the job

def run_job(job, stop, emit):
    """job keys: mode, source, original_url, folder, width, fmt, overrides, clear."""
    ok = failed = skipped = 0
    blocked = False
    fetcher = Fetcher(stop)
    try:
        folder = job['folder']
        referer = None
        direct_data = None
        if job['mode'] == 'file':
            images, referer = load_saved_page(job['source'], job['original_url'])
        else:
            data, final, content_type = fetcher.get(job['source'])
            referer = final
            if content_type.startswith('image/'):
                images, direct_data = [[final]], data
            else:
                images = candidates(data, final)
        emit('note', f'Found {len(images)} image(s).')
        if not images:
            emit('note', 'No images in this page. If they appear in your browser, save the page '
                        'after scrolling to the bottom and use "Saved page".')
        for n in job['overrides']:
            if n > len(images):
                emit('note', f'Warning: image #{n} not found, its width is ignored.')

        cleared = not job['clear']
        for i, sources in enumerate(images, 1):
            if stop.is_set():
                break
            target = job['overrides'].get(i, job['width'])
            error, best, label = None, None, ''
            for src in sources:
                try:
                    if isinstance(src, Path):
                        label = src.name
                        if src.stat().st_size > MAX_BYTES:
                            raise ValueError('File exceeds the 40 MB limit')
                        name, content = src.name, src.read_bytes()
                    elif isinstance(src, tuple):
                        name, content = src
                        label = name
                    else:
                        name = label = src
                        content = direct_data or fetcher.get(src, referer=referer or src)[0]
                    image = open_image(content, target)
                    if image is None:
                        continue
                    if best is None or image.width > best[0].width:
                        best = (image, name)
                    # A small saved copy: see whether the website has a larger one.
                    if image.width >= target or not isinstance(src, (Path, tuple)):
                        break
                except InterruptedError:
                    raise
                except Exception as e:
                    error = error or e
                    blocked = blocked or (best is None and isinstance(e, Blocked))
            if best:
                try:
                    # Empty the folder only once there is something to put in it.
                    if not cleared:
                        clear_folder(folder)
                        cleared = True
                        emit('note', 'Output folder emptied.')
                    saved, before, after = save_image(best[0], best[1], folder, target, job['fmt'], i)
                    ok += 1
                    emit('saved', i, saved, before, after)
                except Exception as e:
                    if not cleared:
                        raise
                    failed += 1
                    emit('failed', i, label, str(e))
            elif error is None:
                skipped += 1
            else:
                failed += 1
                reason = 'Not a supported image' if 'cannot identify' in str(error) else str(error)
                emit('failed', i, label, reason)
            emit('progress', i / len(images))
    except InterruptedError:
        pass
    except Blocked as e:
        failed += 1
        blocked = True
        emit('error', f' {e}')
    except Exception as e:
        failed += 1
        emit('error', f' {e}')
    finally:
        fetcher.close()
        if skipped:
            emit('note', f'Skipped {skipped} tracking pixel(s) or placeholder(s).')
        emit('done', ok, failed, stop.is_set(), blocked)
