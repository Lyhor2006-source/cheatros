# X-Ray with Hide in Recordings

Hide mode uses the protected Metal overlay for a pink, bone-based body
silhouette. This is a reconstruction from projected joints, not the game's
native model shader or an exact copy of its mesh.

The native shader is disabled whenever Hide in Recordings is enabled,
including while no recording is active. Otherwise a screenshot could still
contain the shader because it is part of the game's own image. Native X-Ray
remains available when Hide in Recordings is off.

| X-Ray | Hide | Recording | Native game shader | Protected body overlay |
| --- | --- | --- | --- | --- |
| Off | Either | Either | Off | Off |
| On | Off | Either | On | Off |
| On | On | Off | Off | On, if attached to secure canvas |
| On | On | On | Off | On, if attached to secure canvas |

Config slots 68 and 69 select the native and protected paths. The protected
path also requests projected bones through slot 26 even when Skeleton ESP is
off, and uses ESP Range rather than Aim Range for bone detail. Missing or
invalid joints are omitted rather than replaced with guessed limbs.

The renderer validates secure-canvas attachment each frame. It does not draw
the protected body in the ordinary-view fallback when that canvas is missing.
Recording state does not disable local silhouette rendering.

## Checks

Run with Python 3, a C++17 compiler, and the pinned Dear ImGui v1.90.9 checkout:

```sh
IMGUI=/path/to/imgui-v1.90.9 python -m unittest discover -s tests -p test_xray_capture.py -v
python -m unittest discover -s tests -p test_silent_runtime.py -v
```

On PowerShell, set `$env:IMGUI` to that checkout before running the same Python
commands. All 29 host tests passed. Tests compile and run the actual config
serializer and overlay renderer, check unchanged local geometry while recording,
reject unsecured fallback rendering, check native shader suppression, and
check body-data collection with ESP Master and Skeleton ESP off.

These tests do not observe iOS system screenshots or recording output. The
secure text-canvas hierarchy uses UIKit internals, so attachment alone does
not establish capture exclusion on a particular iOS version. Native UIKit/Metal
execution and capture exclusion remain unverified on this Windows host.

## Device check after rebuilding

Regenerate the encrypted Python payload with the existing payload key, then
rebuild/install the dylib using `.github/workflows/build.yml`. A loose Python
file does not replace the embedded payload.

With X-Ray and Hide enabled, wait for the native effect to restore and the
protected silhouette to appear. Take a system screenshot, then start a screen
recording. Confirm the silhouette stays visible on the device throughout the
recording. Inspect the saved photo and video separately: neither should contain
the protected color, while the normal game image should remain visible. Repeat
after rotating the device and after backgrounding/restoring the app. This device
check has not been performed here.
