# User guide

**English** · [Русский](../ru/guide.md) · [Overview](../../README.md) · [Setup](setup.md)

[Example](#your-first-fit) · [Data format](#composition-and-units) · [History](#history-and-retries) · [Projects](#projects) · [Export](#plots-and-reports)

Curvative Parameter estimates A₁₂ and A₂₁ for binary mixtures of non-electrolytes. Use an isotherm of excess Gibbs energy Gᴱ or total pressure P. If you already have coefficients, use the energy and pressure conversion tool to plot both curves without refitting.

## Your first fit

1. [Start the app](setup.md) and open [Quick fit](http://localhost:8000/quick-fit/?new=1). You can try this without an account.
2. Set the temperature to **298.15 K**. Paste these synthetic measurements in the points field.

   ```csv
   x2;GE
   0.2;320
   0.5;500
   0.8;320
   ```

3. Fit the parameters. Expect **A₁₂ = A₂₁ = 0.8068**. The points lie on the model curve, so RMSE rounds to 0.00 J/mol.
4. Open the residual plot and expand the point table. The exported CSV should contain a header and three measurements.

For a measured series, open the example on the home page. It contains 16 points for 1-chlorobutane and ethanol at 278.15 K. Start the five-step tour in Quick fit or use **Explore** to move either slider. The dashed curve and its RMSE update together. **Reset parameters** restores both values. The table, CSV and pressure check keep using the original fit.

## Composition and units

Auto mode reads `x1`, `x₁`, `x2` or `x₂` from the header. With no header it assumes x₂. Select x₁ explicitly for headerless first-component data. Resolve any conflict between the header and the selector before fitting.

| Input | Accepted units | Default |
|---|---|---|
| Temperature | K | K |
| Excess Gibbs energy | J/mol, kJ/mol | J/mol |
| Pressure | mPa, Pa, kPa, MPa, bar | kPa |

Case matters for mPa and MPa. Separate columns with semicolons, tabs, spaces or commas. For decimal commas use semicolons or tabs between columns.

With the header `x1;GE (kJ/mol)`, the row `0,8;0,3` becomes x₂ = 0.2 and Gᴱ = 300 J/mol. The editor and draft preserve the input. Plots, calculations and saved datasets use x₂ = 1 − x₁. Keep component names and saturation pressures in their original order. The API accepts `basis=auto`, `basis=x1` or `basis=x2` for raw points. Saved datasets already use x₂.

### Spreadsheet editor

Open the table beside the points field. Paste two columns from Excel starting in the composition column, or one column starting at the selected cell. Check highlighted errors before applying. The editor accepts up to 500 rows and omits headers and comments on apply.

| Key | Action |
|---|---|
| Tab / Shift+Tab | Move right / left |
| Enter / Shift+Enter | Move down / up. Enter on the last row adds a row. |
| Ctrl+Z | Undo up to 40 edits |
| Ctrl+Y or Ctrl+Shift+Z | Redo |
| Escape | Close without applying |

## Datasets and fitting methods

To compare optimizers, transfer a Quick fit result to a personal dataset. Sign in or register in the same tab. Check the temperature and points, save the dataset for comparison and run the calculation. Compare all five methods on the same measurements.

Both calculation tabs accept saved datasets or manual input. For energy, enter K and `x2;GE` pairs in J/mol. A single run goes into history even without a dataset. Save the points as a dataset from the form or result to reuse them.

### Pressure datasets

Create a pressure dataset under Datasets. Supply a name, temperature in K, both pure-component saturation pressures P₁⁰ and P₂⁰ in kPa at that temperature, and `x2;P` pairs in kPa. Paste points or upload UTF-8 CSV. Include at least two distinct compositions strictly between 0 and 1. The calculation form selects the saved dataset automatically.

You can also name and save manual pressure input from the calculation form. Saving an older manual result as a dataset opens a prefilled form. Deleting a dataset preserves run history and the inputs stored with each result.

### Check against independent pressure measurements

From Quick fit, choose the measured pressure check. Enter both saturation pressures and a **separate** series of total pressures at the original temperature. Use `x2;P` in kPa. Optionally supply a common absolute pressure uncertainty in kPa.

The prediction keeps the fitted coefficients. Shading marks the composition range of the energy fit. The table flags extrapolation and reports predicted minus measured pressure.

### Compare temperatures

In the public reference library, open a mixture and its Gᴱ(x₂) model. Select two temperatures. Solid and dashed lines show model curves, markers show archived points. Coefficient differences are the second isotherm minus the first. Share the page URL to preserve both selections or download the table.

For personal datasets, open the first dataset and compare isotherms with a second temperature. Check that x₂ refers to the same substance in both. Each series gets its own energy fit over its measured range. Shading marks the overlap.

## History and retries

If a response is lost, retry from the same form. A saved single run or five-method comparison reopens from history. Changing inputs or submitting again after success starts a new run. On reload the tab checks for an unfinished request and links to the result if available. Recovery stores only the request ID in sessionStorage per account and quantity. Check history before rerunning if no link appears.

For `POST /api/calculate/`, pass a UUID as `request_id` and include `save_comparison=1` to save a comparison. IDs are unique per user. Reusing an ID with different inputs returns HTTP 409. Without an ID each save creates a record.

Search by mixture, title, method or exact temperature in K (both `298.15` and `298,15` work). The history link on a result retains filters, sort order and page. Migration 0029 copies available mixture names into saved results.

### Projects

After migration `0030_projects`, open Projects from the profile menu or Ctrl+K. Add a dataset, saved run, isotherm comparison or run comparison to a new or existing project. Comparisons include their sources in series order. An item can belong to several projects.

Projects store links. Removing a link removes dependent comparisons from that project only. Deleting a project leaves datasets and history intact. Deleting a source from history or the catalog breaks its comparison link.

### Compare saved runs

Select two to five single runs of the same quantity in history or a project. History keeps selections across filters and pages in the same tab when sessionStorage is available. Use the cross beside a run number to deselect it. Five-method comparisons open separately.

Click a legend entry to toggle a curve and its points. Check component order before comparing x₂. Each run uses its own points for RMSE and relative error. Use identical measurements to rank methods.

## Plots and reports

Choose **Export** in Quick fit or results, or use the export controls in the Plotly toolbar. Adjust palette, labels, line width, grid and legend. For PDF, choose **Print / PDF** and save as PDF in the browser print dialog. SVG and PNG exports preserve zoom and visible series on white. Line styles distinguish curves in monochrome.

The browser remembers export settings. Apply them to the site to update interactive plots with theme support. Export dimensions only affect files. Restore the site style to reset the screen view.

In a saved result, expand the report and source data section. Choose DOCX language, layout and significant digits for A₁₂ and A₂₁. Toggle the plot and measurements independently. Coefficients and convergence stay in the report. Settings affect standalone DOCX and its ZIP copy. CSV, JSON and LaTeX precision stay unchanged.

## Check how a run ended

For a saved single run, field five in the first CSV metadata row reports `converged=true` when the stopping criterion was met, `converged=false` when it was missed or `converged=unknown` for missing status. Check `stop_reason` for details. An `iteration_limit` exhausts the budget. With `stagnation`, the step no longer changes the parameters. Older records may lack a reason.

For annealing, `cooling_complete` means the schedule ended. It does not guarantee a global minimum. Inspect residuals and error metrics. A fresh UI run draws a new seed. To replay the same data in the same order, take `seed` from the exported JSON `metrics` and call `thermo.optimize("annealing", x, g, temperature, seed=seed)` or `thermo.optimize_pressure("annealing", x, pressure, p1, p2, seed=seed)`. Use the same code revision and recorded NumPy version.
