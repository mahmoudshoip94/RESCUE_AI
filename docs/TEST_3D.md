# RESCUE AI 3D verification

## Automated checks

- Python backend suite, 65 tests passed. Covers environment transitions, map generation, policy updates, cooperative behavior, online persistence, training jobs, API conflicts and analytics.
- Node renderer suite, 3 tests passed. Exercises geometry, animation, camera controls, view switching, WebGL loss and fallback using a mocked WebGL context.
- JavaScript syntax checks passed for all frontend scripts.

## Browser checks

The running copy was checked in the in-app browser with WebGL enabled.

- Expert dynamic Cooperative mission paused, resumed and reached full success with 4 of 4 victims rescued and zero robot collisions.
- Expanded view, 2D and 3D switching, keyboard orbit and camera reset were exercised.
- Training started, cancelled and completed a 16-episode Cooperative run.
- The previous model was reloaded after training.
- Paired analytics, study filters and CSV/JSON export buttons were exercised.
- No browser console errors or warnings were reported.

## Limits

The optional Playwright smoke suite was not run because Python Playwright is not installed. Export button clicks were checked, but downloaded file contents were not inspected in the browser. Mocked renderer tests cannot establish GPU behavior on every device. Browser checks used one local browser environment.

## Reproduce

From the project root:

```sh
python3 -B -m unittest discover -s backend/tests -v
node --test frontend/tests/*.cjs
for file in frontend/*.js; do node --check "$file"; done
```

The Python HTTP integration tests require permission to bind loopback sockets.
