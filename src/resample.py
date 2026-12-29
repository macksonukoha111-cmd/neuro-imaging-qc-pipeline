from pathlib import Path
import numpy as np
import nibabel as nib
from scipy.ndimage import zoom

IN_FILE = Path.home() / "medical-ai-projects" / "day80_data" / "volume.nii.gz"
OUT_DIR = Path("outputs")
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT_FILE = OUT_DIR / "volume_iso_1mm.nii.gz"

TARGET_SPACING = np.array([1.0, 1.0, 1.0], dtype=np.float64)

# 1. Load Day 80 NIfTI
img = nib.load(str(IN_FILE))
data = img.get_fdata(dtype=np.float32)
old_spacing = np.array(img.header.get_zooms()[:3], dtype=np.float64)

# 2. Compute zoom factors so physical size stays the same
zoom_factors = old_spacing / TARGET_SPACING

# 3. Resample (order=1 for images; ALWAYS order=0 for masks)
resampled_data = zoom(data, zoom=zoom_factors, order=1)

# 4. Update affine spacing (axis-aligned demo; later we'll handle rotated scans)
new_affine = img.affine.copy()
for axis in range(3):
    new_affine[axis, axis] = TARGET_SPACING[axis]

# 5. Save resampled NIfTI
nib.save(nib.Nifti1Image(resampled_data.astype(np.float32), new_affine), str(OUT_FILE))

# 6. Reload and verify physical size stayed constant
loaded = nib.load(str(OUT_FILE))
new_spacing = np.array(loaded.header.get_zooms()[:3], dtype=np.float64)

print("Original shape:", data.shape)
print("Original spacing (mm):", tuple(float(v) for v in old_spacing))
print("Original physical size (mm):", tuple(float(v) for v in (np.array(data.shape) * old_spacing)))
print("Zoom factors:", tuple(float(v) for v in zoom_factors))
print("Resampled shape:", loaded.shape)
print("Resampled spacing (mm):", tuple(float(v) for v in new_spacing))
print("Resampled physical size (mm):", tuple(float(v) for v in (np.array(loaded.shape) * new_spacing)))
print("Origin preserved (mm):", loaded.affine[:3, 3].tolist())
print("Min / Max intensity:", float(loaded.get_fdata().min()), float(loaded.get_fdata().max()))
print("Saved file:", OUT_FILE)