# RESCUE AI demonstration

1. On Windows, run `run.bat` from the repository root. On macOS or Linux, run `./run.sh`.
2. The launcher starts the backend on `http://127.0.0.1:8101` and the frontend on `http://127.0.0.1:3101`. Open the frontend address in a browser.
3. Confirm the system reports an online connection.
4. In Training, load a model. Verified Cooperative bundle IDs are `1797691755544170000`, `1797692086879272000` and `1797692398031309000`. The Route Q bundle is `1797625534931407000`.
5. In Simulation, select a loaded Cooperative model, Medium and Dynamic, then keep Automatic online learning selected. The grid shows R1 and R2 at separate reachable starts.
6. Start the mission. Use the 3D controls to orbit or zoom, or select 2D view. Pause, resume and reset the mission as needed.
7. In Analytics, compare fixed and online policies using matched exploration. Controlled Studies reads `docs/phase3-summary.csv`. Export results as CSV or JSON.
8. In Training, show the learning curves and model library. No retraining is required because the saved bundles are included.

Use the [requirements traceability document](REQUIREMENTS_TRACEABILITY.md) to locate the implementation evidence.

Rescue outcomes vary by map and model. Use measured results when describing performance. Historical reports and slides describe earlier versions of the project.
