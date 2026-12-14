# WrongWay Suite 0.4.20 for Linux x86-64

The suite combines the WrongWayScanner 0.4.20 scanner and decoded P59 BIN
editor with a PCM window backed by PCM Hammer 2.0.0. All three use the
dark theme.

The suite scanner includes corrected PID decoding, O2 readings in millivolts,
both-bank fuel-trim logging, multiple simultaneous histogram tables, and a
Linux J2534 adapter option for SAE discovery and recording. Serial DVI remains
the default for GM enhanced data and the A/C-input wideband AFR channel.
Linux x64 scanner builds compile and package the native driver automatically
with `gcc`. See [scanner details](Scanner/README.md) and
[native transport checks](Scanner/Native/README.md). Real PCM streaming with
the updated scanner remains to be verified.

## Install and start

Extract the full archive to its permanent folder. On Ubuntu, Debian or Mint,
open a terminal in that folder and run:

```sh
bash install.sh
./launch.sh
```

On Xfce, open the existing application launcher and choose
**Tuning → WrongWay Suite**. Reinstalling updates the same launcher entry.

The suite can also be started with `./launch.sh`.
The installer uses apt when Python Tk, Mono or util-linux is missing. On
other distributions, install those dependencies through the distribution
package manager before running the script. The scanner's .NET runtime is
bundled. The suite uses an X11 desktop, including XWayland.

## Scan, edit and work with the PCM

- Use **Open log** or **Record** for logs and **Tune BIN** for decoded P59
  calibration editing with a matching XDF. **Save BIN copy** writes a local
  copy with updated checksums.
- Use **Layout** to edit gauges, histogram axes and cell statistics, time
  chart traces, display channels and the live recording profile. Save and
  load layouts as JSON to switch setups. **Layout → Import VCM XML** imports
  channel lists, graph tables, layouts and math parameters. Each histogram
  table can have its own sample filter.
- Use **Tools → Maths** to create formula channels for live and recorded
  data. VCM formulas support time windows, boolean logic and `[PID.UnitID]`
  references. Open **Tune BIN → Edit → User Defined Parameters** to define and
  scale calibration scalars and tables by BIN offset.
- **Tools → Telemetry Hub** indexes opened or recorded logs and exports JSON
  telemetry bundles. **VCM control preview** shows draft frames offline.
- **Channels** opens with the catalog for P59 OS 12587811. Search by name or
  PID, or use **+** to add a channel to the recording profile. **Read ECM PIDs**
  queries the ECM and filters the list to reported standard and responding
  enhanced PIDs.
- `./launch.sh scanner --catalog 12587811` exports the catalog as JSON.
  `./launch.sh scanner --scanner-status` reads the running scanner as JSON.
  See [the scanner README](Scanner/README.md#read-the-scanner-from-tools) for
  access from the host of a live VM.
- Choose a numeric map to see its 2D profile, current and reference 3D
  surfaces, and editable table. Click a plotted point to select its table
  cell. Drag to rotate a surface, scroll to zoom, and select **Reset view**
  to restore the default angle. **Compare BIN** supplies the reference surface.
- Open **Tools → PCM & flashing** in the scanner to read the connected P01
  or P59. The PCM window receives the scanner's selected serial port.
- Open **Tools → LM7 to ’95 F-150 wiring guide** for the one-sheet schematic
  and detailed connector views. Both PDFs can be saved offline.
- With an OBDX Pro GT on USB, select **OBDX**, then **Read properties** and
  **Read full backup**. Select the edited BIN for **Validate BIN**,
  **Compare with PCM** or **Test write**. The write dialog reviews the
  selected mode, edited file and original backup before sending a write.
- Close the PCM window to use the adapter in the scanner again. To launch
  the PCM window directly, use `./launch.sh pcm`. A suite session lock
  keeps the launcher from starting a second session for the same user.

Physical GT/P59 flashing remains unverified. See `VALIDATION.txt` and the
component documentation in `Scanner/README.md` and `PCM/README.md`.

## Build from source

With the .NET 8 SDK, build the self-contained Linux x86-64 scanner and editor:

```sh
dotnet publish Scanner/Source/WrongWayScanner.csproj -c Release -o build/scanner
install -m 755 build/scanner/WrongWayScanner Scanner/WrongWayScanner
```

The PCM tool uses Python Tk and the bundled Mono backend. Build instructions
and licensing for that component are in `PCM/README.md`.

## Create a live USB from Windows

The Windows creator formats a selected USB drive and installs WrongWay Tuning
Live with persistent storage. See the [creator instructions](LiveUsbCreator/README.md)
and download the [Windows release](https://github.com/dynapetey/Wrongway-Tuning-suite/releases/tag/live-usb-creator-v0.4.8).

## Boot the Linux live ISO

Use the [0.4.9 live ISO release](https://github.com/dynapetey/Wrongway-Tuning-suite/releases/tag/live-iso-v0.4.9)
for the latest scanner and **Scan → Read ECM PIDs**. It opens the scanner
automatically and includes the Linux PCM Hammer backend. See the [ISO instructions](LiveUsbCreator/README.md#linux-live-iso)
for writable USB and VM boot, checksums, and how to rebuild the image.


## AI Idle review (P59 OS 12587811)

Open **Tools → AI Idle**, select the **AI Idle P59** profile, and record through the native scanner. The bridge reviews the same scan session; it does not open another adapter. Automatic review is opt-in and runs every 30 seconds while recording. Open a saved log and select Review current telemetry to use the same local model for historical diagnostics. Partial measurements and stale snapshots remain eligible for limited diagnostic inference; report flags identify missing evidence and prevent interpreting them as live or as proof of the current tune. A known mismatched OS or fewer than two usable RPM samples still blocks P59-specific model review. It is advisory-only; no PCM write or calibration edit is implemented.

Python 3 and local Ollama with `qwen2.5:1.5b` are required for AI review. The operator-selected Rev8l evidence data is private and is intentionally excluded from this public repository and publish outputs. Copy the exact private evidence folder supplied with the operator’s evidence package into `Assets/AI-Evidence-Rev8l/evidence/` next to the installed scanner assets. The bridge checks the pinned BIN hash, OS, additive checksums and 14 locked definitions; without matching private evidence it fails closed. Never substitute an unrelated BIN or upload evidence to this repository.

The selected working image is not authenticated stock or proof of installed PCM contents. No controller writes, live vehicle safety validation, or performance guarantees are implied. Run `WrongWayScanner --self-test` for scanner regression checks and synthetic AI bridge validation (no local model or private evidence required for synthetic checks).
