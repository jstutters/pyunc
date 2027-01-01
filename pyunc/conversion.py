from __future__ import print_function
import sys
import nibabel as nib
import numpy as np


def unc_to_nifti(unc, flip_lr=False):
    pix, aff = dcm_affine(unc, flip_lr=flip_lr)
    nii = nib.Nifti1Image(pix, aff)
    nii.header.set_xyzt_units(xyz='mm')
    nii.set_qform(aff, 1, update_affine=True)
    nii.set_sform(np.eye(4), code=0)
    nii.update_header()
    return nii


def _or_default(value, name, default):
    """Use a default for information that is missing from the header."""
    if value is None:
        print('No {0} in header, using {1}.'.format(name, default), file=sys.stderr)
        return default
    return value


def _slice_positions(header, iop):
    """Get the position of the first slice and the step from one slice to the next."""
    positions = [s.dicom.get('Image Position (Patient)') for s in header.slices] or [None]
    T1 = positions[0] or _or_default(
        header.image_position_patient_coordinates, 'image position', [0, 0, 0]
    )
    T1 = np.array([T1]).T
    dz = header.pixel_z_size
    if len(positions) > 1 and positions[0] and positions[-1]:
        Tn = np.array([positions[-1]]).T
        k = (T1 - Tn) / (1 - len(positions))
        # the default orientation may not fit this direction, only the length is used then
        if k.any() and header.image_orientation_patient_coordinates is not None:
            return T1, k
        dz = np.linalg.norm(k) or dz
    print('No usable slice direction in header, using row x column.', file=sys.stderr)
    dz = _or_default(dz, 'pixel_z_size', 1.0)
    return T1, np.array([np.cross(iop[0:3], iop[3:6])]).T * dz


def dcm_affine(unc, flip_lr=False):
    iop = _or_default(
        unc.header.image_orientation_patient_coordinates,
        'image orientation', [1, 0, 0, 0, 1, 0]
    )
    F = np.array(
        [[iop[0], iop[3]],
         [iop[1], iop[4]],
         [iop[2], iop[5]]]
    )
    dr = _or_default(unc.header.pixel_x_size, 'pixel_x_size', 1.0)
    dc = _or_default(unc.header.pixel_y_size, 'pixel_y_size', 1.0)
    T1, k = _slice_positions(unc.header, iop)

    R = np.eye(4, 4)
    R[0:3, 0] = F[:, 0] * dr
    R[0:3, 1] = F[:, 1] * dc
    R[0:3, 2] = k[:, 0]
    R[0:3, 3] = T1[:, 0]

    absR = np.abs(R[0:3, 0:3])
    ixyz = np.argmax(absR[0:3, 0:3], axis=0)
    if ixyz[1] == ixyz[0]:
        absR[ixyz[1], 1] = 0
        ixyz[1] = np.argmax(ixyz[:, 1])
    if np.any(ixyz[2] == ixyz[0:2]):
        ixyz[2] = np.setdiff1d(np.array(range(0, 2)), ixyz[1:3])

    # convert LPS to RAS
    R[0:2, :] *= -1.0

    perm = np.argsort(ixyz)
    acq_3d = unc.header.dicom.get('MR Acquisition Type', '') == '3D'
    axes_sorted = np.all(np.equal(np.array(range(3)), perm))
    if acq_3d and not axes_sorted:
        pixels = unc.pixels.T
        pixels = np.flip(pixels, axis=2)
        R[:, 0:3] = R[:, perm]
        ixyz = ixyz[perm]
        pixels = np.transpose(pixels, perm)
    else:
        pixels = np.flip(unc.pixels.T, 1)
        pixels = np.rot90(pixels, k=2, axes=(0, 2))
        pixels = np.rot90(pixels, k=2, axes=(0, 1))

    ind4 = ixyz + np.array([0, 4, 8])
    flp = np.zeros(3)
    flp[R.flatten(order='F')[ind4] < 0] = 1
    d = np.linalg.det(R[0:3, 0:3]) * np.prod(1 - flp * 2)
    if d > 0:
        if flp[0] == 1:
            flp[0] = 0
        else:
            flp[1] = 1
    diag_arg = np.concatenate(((1 - flp * 2), np.array([1])))
    rotM = np.diag(diag_arg)
    rotM[0:3, 3] = (np.array(unc.dimv[3:0:-1]) - 1) * flp
    R = np.dot(R, np.linalg.inv(rotM))
    pixels = np.rot90(pixels, k=2, axes=(0, 2))
    pixels = np.rot90(pixels, k=2, axes=(0, 1))
    if flip_lr:
        if flp[1] == 1:
            flip_axis = 2
        else:
            flip_axis = 0
        pixels = np.flip(pixels, axis=flip_axis)
    return pixels, R
