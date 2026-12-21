# ImageDownloader

Place your icon.png in this folder (square transparent PNG recommended). The app uses it for the window icon; build.bat converts it to an ICO for the executable and bundles the PNG.

Windows PowerShell setup:
```
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```
Run build.bat to create dist\ImageDownloader.exe. One-file builds extract dependencies at startup and may be slower than folder builds.

Per image: click Per image, add image number/width pairs, and Save. Numbers are 1-based in the order unique URLs are discovered in the HTML, not necessarily visual page order. The main width is the default for all other images. Out-of-range overrides are logged. The editor is a separate scrollable window so the activity log does not move.
