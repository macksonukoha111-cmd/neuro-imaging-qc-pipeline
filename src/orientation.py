from pathlib import Path
import numpy as np
import nibabel as nib

IN_FILE = Path("outputs/volume_iso_1mm.nii.gz")
OUT_FILE = Path("outputs/volume_iso_1mm_ras.nii.gz")
OUT_FILE.parent.mkdir(parents=True, exist_ok=True)


def marker_voxel(arr: np.ndarray) -> tuple[int, int, int]:
    """Return (x, y, z) index of the bright anatomical marker."""
    return tuple(int(v) for v in np.unravel_index(np.argmax(arr), arr.shape))


def voxel_to_world(affine: np.ndarray, ijk: tuple[int, int, int]) -> list[float]:
    """Convert a voxel index (i, j, k) to physical world mm (x, y, z)."""
    world = affine @ np.array([ijk[0], ijk[1], ijk[2], 1.0])
    return [float(v) for v in world[:3]]


# 1. Load Day 81 isotropic volume and add a synthetic Right-side marker
img = nib.load(str(IN_FILE))
data = img.get_fdata(dtype=np.float32).copy()
data[50, 10, 5] = 999.0  # Unique bright landmark (represents a right-hemisphere lesion)

ras_orig = nib.Nifti1Image(data, img.affine)
orig_ijk = marker_voxel(data)

# 2. Simulate an LPS-oriented scan (same physical patient, flipped X and Y storage)
lps_data = np.flip(data, axis=(0, 1)).copy()
lps_affine = img.affine.copy()
lps_affine[0, 0] *= -1.0
lps_affine[1, 1] *= -1.0
lps_affine[0, 3] = (data.shape[0] - 1) * abs(lps_affine[0, 0])
lps_affine[1, 3] = (data.shape[1] - 1) * abs(lps_affine[1, 1])

lps_img = nib.Nifti1Image(lps_data, lps_affine)
lps_ijk = marker_voxel(lps_data)

# 3. Detect orientation and reorient safely to canonical RAS+
lps_codes = nib.aff2axcodes(lps_img.affine)
needs_reorient = lps_codes != ("R", "A", "S")
canon_img = nib.as_closest_canonical(lps_img)
canon_data = canon_img.get_fdata(dtype=np.float32)
canon_codes = nib.aff2axcodes(canon_img.affine)
canon_ijk = marker_voxel(canon_data)

nib.save(canon_img, str(OUT_FILE))

print("Original orientation:", nib.aff2axcodes(ras_orig.affine))
print("Original marker voxel:", orig_ijk, "-> world (mm):", voxel_to_world(ras_orig.affine, orig_ijk))
print("Simulated LPS orientation:", lps_codes, "| needs_reorient:", needs_reorient)
print("LPS marker voxel:", lps_ijk, "-> world (mm):", voxel_to_world(lps_img.affine, lps_ijk))
print("Reoriented orientation:", canon_codes)
print("Reoriented marker voxel:", canon_ijk, "-> world (mm):", voxel_to_world(canon_img.affine, canon_ijk))
print("Exact data match:", bool(np.allclose(canon_data, data)))
print("Saved file:", OUT_FILE)