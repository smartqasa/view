# Testing the View integration

Use Linux with Python 3.14, the Python development headers, a C++ compiler,
and libturbojpeg. Run these commands from the repository root.

```sh
uv venv --python 3.14 .venv
source .venv/bin/activate
uv pip install -r requirements-test.txt playwright
python -m playwright install chromium
python -m pytest -q
ruff check custom_components tests package_view.py
```

To reuse Chromium, set `VIEW_TEST_CHROMIUM` to its executable path.

The test suite packages the integration and loads it in disposable Home
Assistant instances on loopback. It exercises registration, permissions,
status, notifications, tracking, and remote controls. The browser tests
also verify device navigation, Android Auto, and tablet enrollment.

To regenerate the [Android Auto example](docs/images/android-auto.png)
with sample devices, run the editor test locally and inspect the generated
image before committing it.

```sh
mkdir -p build/previews
VIEW_AUTO_PREVIEWS="$PWD/build/previews" python -m pytest -q tests/test_auto_panel.py
cp build/previews/editor-day.png docs/images/android-auto.png
```
