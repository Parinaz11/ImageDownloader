# ImageDownloader

<div align="center">

  <img src="icon.png" alt="ImageDownloader Logo" width="100">

  <h1>ImageDownloader</h1>

  <p><strong>Download. Resize. Organize.</strong></p>

  <p>
    A lightweight Windows desktop application for downloading images from webpages
    and resizing them to custom widths while preserving their original aspect ratios.
  </p>

  <p>
    <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python">
    <img src="https://img.shields.io/badge/GUI-CustomTkinter-6C63FF?style=flat-square" alt="CustomTkinter">
    <img src="https://img.shields.io/badge/Platform-Windows-0078D4?style=flat-square&logo=windows&logoColor=white" alt="Windows">
    <img src="https://img.shields.io/badge/Packaging-PyInstaller-FFD43B?style=flat-square" alt="PyInstaller">
  </p>

  <p>
    <a href="#features">Features</a> &nbsp;·&nbsp;
    <a href="#preview">Preview</a> &nbsp;·&nbsp;
    <a href="#installation">Installation</a> &nbsp;·&nbsp;
    <a href="#usage">Usage</a> &nbsp;·&nbsp;
    <a href="#building-the-executable">Build</a>
  </p>

</div>

---

## Overview

**ImageDownloader** is a desktop utility designed to simplify downloading and resizing images from the web.

Provide a webpage or direct image URL, configure your preferred output dimensions, and let the application handle the rest.

With a modern dark interface, individual image width settings, download progress tracking, and flexible output management, ImageDownloader makes handling multiple images straightforward.

## Features

<table>
  <tr>
    <td width="50%" valign="top">
      <h3>Image Downloading</h3>
      Download images directly from individual URLs or extract images from webpages.
    </td>
    <td width="50%" valign="top">
      <h3>Custom Resizing</h3>
      Set a default output width and automatically calculate the corresponding height.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>Individual Image Widths</h3>
      Assign different output widths to specific images using their image numbers.
    </td>
    <td width="50%" valign="top">
      <h3>Aspect Ratio Preservation</h3>
      Maintain original image proportions without stretching or cropping.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>Multiple Output Formats</h3>
      Export images as PNG, JPEG, or WebP.
    </td>
    <td width="50%" valign="top">
      <h3>Output Management</h3>
      Select a destination folder, open it directly, or optionally clear its contents before downloading.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>Download Progress</h3>
      Monitor downloads through the built-in progress indicator and activity log.
    </td>
    <td width="50%" valign="top">
      <h3>Standalone Executable</h3>
      Package the application into a single Windows executable using PyInstaller.
    </td>
  </tr>
</table>

## Preview

<div align="center">

  <!-- Replace with an actual application screenshot -->

  <img src="screenshots/main-window.png" alt="ImageDownloader main interface" width="85%">

  <p><em>ImageDownloader desktop interface</em></p>

</div>

## Image Resizing

ImageDownloader automatically calculates the output height based on the original image dimensions and the requested width.

The aspect ratio is preserved using the following formula:

\[
H_{\text{new}} =
H_{\text{original}} \times
\frac{W_{\text{new}}}{W_{\text{original}}}
\]

For example:

| Original Dimensions | Target Width | Output Dimensions |
|:-------------------:|:------------:|:-----------------:|
| 1920 × 1080 | 1200 px | 1200 × 675 |
| 1600 × 1200 | 800 px | 800 × 600 |
| 1000 × 1000 | 500 px | 500 × 500 |

### Individual Image Widths

You can specify different widths for individual images while maintaining a default width for all other images.

For example, with a default width of 1000 px:

| Image Number | Target Width |
|:------------:|:------------:|
| Image 1 | 1200 px |
| Image 2 | Default (1000 px) |
| Image 3 | 800 px |
| Image 4 | Default (1000 px) |
| Image 5 | 1920 px |

Image numbers correspond to the order in which unique image URLs are discovered.

## Installation

### Requirements

- Windows 10 or Windows 11
- Python 3.10 or later
- pip

### 1. Clone the repository

```bash
git clone https://github.com/Parinaz11/ImageDownloader.git
```

### 2. Navigate to the project directory

```bash
cd ImageDownloader
```

### 3. Create a virtual environment

```bash
py -3.10 -m venv .venv
```

### 4. Install dependencies

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 5. Run the application

```powershell
.\.venv\Scripts\python.exe app.py
```

## Usage

1. Launch ImageDownloader.
2. Enter a webpage or image URL, or choose **Saved page** and select a `.html` / `.mhtml` file saved from your browser.
3. Specify the default output width.
4. Optionally configure individual image widths.
5. Select an output format.
6. Choose your destination folder.
7. Decide whether to keep existing files or clear the output folder.
8. Start downloading and monitor the progress.

## Building the Executable

ImageDownloader includes a `build.bat` script to automate the PyInstaller packaging process.

### Build Instructions

1. Make sure all dependencies are installed.
2. Place `icon.png` in the project root, alongside `app.py`.
3. Run the build script from PowerShell:

```powershell
.\build.bat
```

4. Wait for the build to complete.

The executable will be generated at:

```text
dist/
└── ImageDownloader.exe
```

### Packaging Configuration

The application uses PyInstaller with the following options:

| Option | Purpose |
|:------:|---------|
| `--onefile` | Package the application into one executable |
| `--windowed` | Hide the console window |
| `--clean` | Clean previous build cache |
| `--noupx` | Disable UPX compression |
| `--icon` | Embed the custom Windows application icon |

The resulting executable can run on compatible Windows systems without requiring a separate Python installation.

## Output Folder Management

ImageDownloader provides two output folder modes:

<table>
  <tr>
    <th>Mode</th>
    <th>Behavior</th>
  </tr>
  <tr>
    <td><strong>Keep Existing Files</strong></td>
    <td>New downloads are saved alongside existing files.</td>
  </tr>
  <tr>
    <td><strong>Clear Output Folder</strong></td>
    <td>Existing files and subfolders are deleted before downloading begins. Confirmation is required.</td>
  </tr>
</table>

**Note:** Folder cleanup permanently deletes existing contents. Use a dedicated output directory when enabling this option.

## Limitations

- JavaScript-rendered webpages may not expose their images through standard HTML extraction.
- Some websites restrict automated downloads.
- Login-protected or authenticated content may not be accessible.
- Download availability depends on the source website and its server configuration.

## Technologies

<div align="center">

  <img src="https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/CustomTkinter-6C63FF?style=for-the-badge" alt="CustomTkinter">
  <img src="https://img.shields.io/badge/Pillow-3776AB?style=for-the-badge" alt="Pillow">
  <img src="https://img.shields.io/badge/Requests-2CA5E0?style=for-the-badge" alt="Requests">
  <img src="https://img.shields.io/badge/BeautifulSoup-3B8060?style=for-the-badge" alt="BeautifulSoup">
  <img src="https://img.shields.io/badge/PyInstaller-F4C542?style=for-the-badge" alt="PyInstaller">

</div>

| Technology | Purpose |
|------------|---------|
| Python | Application logic |
| CustomTkinter | Desktop graphical interface |
| Pillow | Image processing and resizing |
| Requests | HTTP requests and image downloading |
| BeautifulSoup | HTML parsing and image extraction |
| PyInstaller | Executable packaging |

## Project Structure

```text
ImageDownloader/
│
├── app.py
├── engine.py
├── icon.png
├── icon.ico
├── make_icon.py
├── build.bat
├── requirements.txt
├── README.md
├── LICENSE
├── .gitignore
│
└── screenshots/
    └── main-window.png
```

## License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for details.

---

<div align="center">

  **ImageDownloader**

  <sub>Download images. Resize effortlessly. Keep everything organized.</sub>

</div>