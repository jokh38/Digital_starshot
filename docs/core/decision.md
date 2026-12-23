# Decisions

- **Pass criteria (user, 2026-12-23):** laser and DR offsets must be below 1 mm. Applied to the
  straight-line distance from the radiation center, for each separately
  (`OFFSET_TOLERANCE_MM`). The overall result also requires pylinac's wobble diameter < 1 mm.
- **pylinac input is PNG:** JPEG artifacts changed the measured wobble diameter from 0.205 to
  0.190 mm on `data/24`.
- **Laser detection receives RGB:** the detector isolates green. Results differ from the earlier
  grayscale input by up to 0.07 mm per axis on the sample images.
