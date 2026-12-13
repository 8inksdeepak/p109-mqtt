# Using Coating Monitor

**Current station · 13 December 2026** · [Project overview](README.md) · [Code guide](docs/CODE_GUIDE.md)

The pictures on this page show the current station in **SIMULATION** mode. Everything shown comes from a 14-second demonstration with trial ID `DEMO`. No machine was connected. Use the installed station to follow the screen instructions. The public measurement examples run separately.

## Overview

![Coating Monitor showing the coating line, three dosing pumps and the temperatures in the DEMO simulation](docs/images/overview-demo.png)

I first check the **source** and **trial number** at the top. Then I look at the process diagram and compare the readings under it. A green device indicator tells me the software received a status. I still need to check the individual measurements.

| What I see | What it means in this example |
| --- | --- |
| Line speed of 3.08 m/min | The simulated foil is travelling just over three metres per minute. |
| Total flow of 181.11 mL/min | The three displayed flows add up to 81.94 + 58.66 + 40.52 = 181.12 mL/min. The screen rounds the individual values separately, which accounts for the 0.01 difference. |
| Dryer temperature of 79 °C | This is the simulated dryer reading. The separate infrared and contact sensors measure temperatures at their own positions. |
| Wet thickness shown as a dash | The simulation has total thickness readings, but it does not supply a valid matching reference for the bare foil and a confirmed wet sample. |
| Pump 1 pressure difference of 0.26 bar | Pressure before the filter is about 1.58 bar and after it is about 1.32 bar. A change in the difference is a reason to compare both readings over time. |

## Thickness Profile

![Latest complete simulated scan across 300 millimetres with a mean of 67.07 micrometres](docs/images/browser-demo.png)

The horizontal scale is the position across the foil in millimetres. The vertical scale shows thickness in micrometres. **Scan history** contains two completed scans. Select one to inspect it. The scan shown here is `S000001`.

The chart and scan details show **67.07 µm**, the average of all **61 profile points**. At the 300 mm edge the thickness is **68.53 µm**. This is one point in the same scan. The current axis position indicates where the slide is now, even when you select a completed scan. [Check the calculation and the 61 points](docs/CODE_GUIDE.md#4-build-a-thickness-profile).

The profile shows simulated total thickness. The lowest value is **65.82 µm** and the highest is **68.69 µm**. The range is **2.87 µm**. The low point near 95 mm is easy to miss if we only look at the mean. I would compare the same position in the other scan before deciding what to investigate.

Use **Export** while the required scan is available. The numeric recording in this demonstration did not restore the scan lists after reopening. Keep the original data and check the exported positions before finishing the trial.

## Trends

<img src="docs/images/trends-phone-demo.png" alt="Current phone layout showing Dosing 1 flow and pressure during the simulation" width="300">

The phone shows **81.94 mL/min** for Dosing 1 and **1,578 mbar** underneath. On Overview, the same pressure is rounded to **1.58 bar**. The change in unit explains why the numbers look different.

Select the time window that covers the change you want to inspect. A gap means there is no usable point for that part of the trace. The graph groups readings to keep the view manageable. A Trends download contains the displayed series and can contain fewer rows than the original.

## Camera and station pages

- **Camera** shows the current preview. Opening a saved numeric trial does not automatically open an earlier video. The administrator uses **Camera QR** to pair a sending device. Video recording and timing checks are separate from recording numbers.
- **Drive** shows the slide readings. The machine controller handles movement.
- **Diagnostics** helps identify missing or delayed input.
- **Settings** manages station preferences. Administrative functions require the administrator role on the configured station.

## How I check a trial

1. Confirm the source and trial number. A new number typed on the page cannot change what the source is sending.
2. Check the units and whether every required reading is updating. Note any unavailable channels.
3. Start numeric recording on the station. Wait for the first saved reading before assuming data is being written.
4. Save the required scans and keep any video with its trial number and time.
5. Stop recording and reopen the same trial. Compare the saved times, units, gaps and files with the original measurements. Check the backup independently.

## How I would hand a trial over

If I leave the lab after the run, the next person should be able to answer one question without calling me. **Where on the sample did we see a change, and what was happening there?** I would save the following note beside the original files. The note is manual.

| Trial note | What I would enter |
| --- | --- |
| Identity | Trial number used by the source, recording day, time zone, material, foil reference, coated face and pass number |
| One planned change | What we varied, the comparison trial and what we kept the same |
| Mark on the foil | Which edge is zero, position across the width, location along the foil, lap, observation time and who identified it |
| Process readings | Requested and measured flow, dosing or return route, pressures on each side of the filter, actual line speed and any missing input |
| Result | Scan ID, wet or dry condition, centre and both edges, repeat measurement, sensor locations, temperature history and visible observations |
| Files to keep | Original exports, selected scan, numeric recording, event notes, video and timing log if used, and the checked backup location |
| Decision | What we know, what is still uncertain, what we want to check next and who will do it |

### What if the readings disagree?

- **Flow looks normal but the coating is thin.** Verify that the pump was feeding its layer. Compare speed and coated width. In the [three simulated trials](README.md#what-can-go-wrong-even-when-the-pump-looks-normal), pump 2 reads 58.66 mL/min in two runs. Only one sends that flow to the head.
- **The profile looks different on the return scan.** Check actual positions and the direction of travel. Repeat on the same stationary sample before treating a change as a coating defect. On a moving foil the two sweeps can measure different sections.
- **The drying curve is steady while the appearance changes.** Confirm which surface each sensor saw, where it was mounted and when that section passed it. Check the separate drying observation for the same sample.
- **A video and a graph appear to disagree.** Check the saved clip, recording start and time difference between devices. Allow for the travel time between the camera and sensor before matching events.
- **The saved chart looks smoother.** Check the underlying source file and the time window. A chart download can have fewer points than the recording. The screenshot, trend export and original measurement file serve different purposes.

For the code behind these checks, see [how the programs work together](docs/CODE_GUIDE.md#how-the-programs-work-together).
