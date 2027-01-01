"""UNC conversion tests."""

import numpy as np
import pytest
from pyunc.conversion import unc_to_nifti
from pyunc.header import UNCHeader
from fixtures import flair, no_info, no_slice_headers, spine, t13d, pdt2


POSITION = '<0x0020, 0x0032> Decimal String, REL Image Position (Patient)={0}\\{1}\\{2}'


def test_2d_conversion(spine):
    # expected value from dcm2niix v1.0.20170623
    expected_qform = np.array([
        [-6.69590948e-01, -5.75567974e-04, 4.09939091e-02, 7.17391205e+01],
        [3.24284079e-08, 6.68045511e-01, 2.27797188e-01, -7.21104355e+01],
        [8.33846604e-03, -4.62215433e-02, 3.29186962e+00, -7.47424622e+01],
        [0.00000000e+00, 0.00000000e+00, 0.00000000e+00, 1.00000000e+00]
    ])
    nii = unc_to_nifti(spine)
    assert np.allclose(nii.get_qform(), expected_qform)


def test_3d_conversion(t13d):
    # expected value from dcm2niix v1.0.20170623
    expected_qform = np.array([
        [9.97147244e-01, -1.92868142e-02, 7.29574222e-02, -9.45174637e+01],
        [2.74663883e-02, 9.93234627e-01, -1.12829829e-01, -1.00241058e+02],
        [-7.02876179e-02, 1.14511980e-01, 9.90932210e-01, -1.22561035e+02],
        [0.00000000e+00, 0.00000000e+00, 0.00000000e+00, 1.00000000e+00]
    ])
    nii = unc_to_nifti(t13d)
    assert np.allclose(nii.get_qform(), expected_qform)


def test_split_conversion(pdt2):
    # expected value from dcm2niix v1.0.20170623
    expected_affine = np.array([
        [-9.97148573e-01, -1.92868151e-02, 2.18872011e-01, 1.18133919e+02],
        [-2.74664238e-02, 9.93234634e-01, -3.38489085e-01, -9.25773315e+01],
        [7.02877119e-02, 1.14511982e-01, 2.97279334e+00, -8.33553391e+01],
        [0.00000000e+00, 0.00000000e+00, 0.00000000e+00, 1.00000000e+00]
    ])
    e1, e2 = pdt2.split_echoes()
    nii_e1 = unc_to_nifti(e1)
    nii_e2 = unc_to_nifti(e2)
    assert np.allclose(nii_e1.header.get_best_affine(), expected_affine, atol=1e-6)
    assert np.allclose(nii_e2.header.get_best_affine(), expected_affine, atol=1e-6)


def test_ascii_conversion(flair):
    _ = unc_to_nifti(spine)


def test_conversion_without_slice_headers(no_slice_headers, capsys):
    # calculated from the orientation, position and voxel size in the general header
    expected_qform = np.array([
        [-9.74463756e-01, 6.39607568e-02, 2.67371430e-02, 1.15621007e+02],
        [6.25897764e-02, 9.68381911e-01, -3.37455240e-01, -1.07350387e+02],
        [1.58262845e-02, 1.09054969e-01, 2.98084020e+00, -6.02220170e+01],
        [0.00000000e+00, 0.00000000e+00, 0.00000000e+00, 1.00000000e+00]
    ])
    nii = unc_to_nifti(no_slice_headers)
    assert np.allclose(nii.get_qform(), expected_qform, atol=1e-4)
    assert 'No usable slice direction in header' in capsys.readouterr()[1]


def test_conversion_without_info(no_info, capsys):
    # axial slices with 1 mm voxels
    expected_qform = np.array([
        [-1, 0, 0, 0],
        [0, 1, 0, -223],
        [0, 0, 1, 0],
        [0, 0, 0, 1]
    ])
    nii = unc_to_nifti(no_info)
    assert np.allclose(nii.get_qform(), expected_qform)
    assert 'No image orientation in header' in capsys.readouterr()[1]


def test_conversion_without_geometry(spine):
    spine.header = UNCHeader('comment=spine', ['history=none', 'date=unknown'])
    nii = unc_to_nifti(spine)
    assert nii.shape == (224, 224, 23)
    assert np.allclose(nii.header.get_zooms(), 1)


@pytest.mark.parametrize('step, dz', [
    ([5, 0, 0], 5),
    ([0, 5, 0], 5),
    ([3, 0, 4], 5),
    ([0, 0, 0], 1),
])
def test_conversion_without_orientation(spine, step, dz):
    # axial slices, whatever the direction of the positions is
    positions = [POSITION.format(*[i * s for s in step]) for i in range(23)]
    spine.header = UNCHeader('comment=spine', positions)
    expected_qform = np.array([
        [-1, 0, 0, 0],
        [0, 1, 0, -223],
        [0, 0, dz, 0],
        [0, 0, 0, 1]
    ])
    nii = unc_to_nifti(spine)
    assert np.allclose(nii.get_qform(), expected_qform)


def test_conversion_slices_at_same_position(spine):
    general = 'Image_Orientation_Patient_Coordinates=1\\0\\0\\0\\1\\0\npixel_z_size=3.3'
    spine.header = UNCHeader(general, [POSITION.format(1, 2, 3)] * 23)
    nii = unc_to_nifti(spine)
    assert np.allclose(nii.header.get_zooms(), [1, 1, 3.3])


@pytest.mark.parametrize('slice_info', [
    [POSITION.format(1, 2, 3)],
    [POSITION.format(1, 2, 3), 'comment=no position'],
])
def test_conversion_first_slice_position(spine, slice_info):
    # the general position is a different one
    spine.header = UNCHeader('Image_Position_Patient_Coordinates=100\\100\\100', slice_info)
    nii = unc_to_nifti(spine)
    assert np.allclose(nii.affine[0:3, 3], [-1, -225, 3])
