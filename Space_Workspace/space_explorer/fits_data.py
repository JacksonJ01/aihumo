"""Memory-limited FITS inspection, spectra, and optional WCS cross-mission overlays."""
from __future__ import annotations
from pathlib import Path
import numpy as np


def _Astropy():
    from astropy.io import fits
    from astropy.wcs import WCS
    return fits, WCS


class FitsDataset:
    def __init__(self, path: str | Path):
        fits, _ = _Astropy()
        self.Path = Path(path)
        self.Hdul = fits.open(str(path), memmap=True, lazy_load_hdus=True)
        # Only inspect FITS header dimensions here. Do not materialize all HDUs;
        # some large compressed image HDUs would otherwise decompress eagerly.
        self.Extensions = []
        for idx, h in enumerate(self.Hdul):
            hdr = h.header
            ndim = int(hdr.get('ZNAXIS', hdr.get('NAXIS', 0)) or 0)
            if ndim in (2, 3) and getattr(h, 'is_image', False):
                prefix = 'ZNAXIS' if 'ZNAXIS' in hdr else 'NAXIS'
                shape = tuple(int(hdr.get(f'{prefix}{i}', 0)) for i in range(ndim, 0, -1))
                if all(n > 0 for n in shape):
                    self.Extensions.append((idx, h.name or f'HDU {idx}', shape))
        if not self.Extensions:
            self.Hdul.close()
            raise ValueError('No supported 2D image or 3D cube in FITS')
        self.HduIndex = self.Extensions[0][0]

    def SelectExtension(self, index: int):
        if index not in [i for i, *_ in self.Extensions]:
            raise ValueError('Unsupported extension')
        self.HduIndex = index

    @property
    def Header(self):
        return self.Hdul[self.HduIndex].header

    @property
    def Shape(self):
        return next(shape for idx, _, shape in self.Extensions if idx == self.HduIndex)

    @property
    def Planes(self):
        return self.Shape[0] if len(self.Shape) == 3 else 1

    def Sample(self, plane=0, max_dimension=1000):
        arr = self.Hdul[self.HduIndex].data
        if len(arr.shape) == 3:
            arr = arr[plane]
        h, w = arr.shape
        scale = max(1, int(np.ceil(max(h,w) / max_dimension)))
        # Downsample BEFORE floating conversion. Never allocate original-sized float copies.
        data = np.asarray(arr[::scale, ::scale], dtype=np.float32)
        return data, scale

    def PixelSpectrum(self, x: int, y: int):
        arr = self.Hdul[self.HduIndex].data
        if arr.ndim != 3:
            return None
        if not 0 <= x < arr.shape[2] or not 0 <= y < arr.shape[1]:
            return None
        return np.asarray(arr[:, y, x], dtype=np.float32)

    def Wcs(self, step: int = 1):
        _, WCS = _Astropy()
        hdr = self.Header
        wcs = WCS(hdr)
        if wcs.pixel_n_dim == 3:
            wcs = wcs.celestial
        if not wcs.has_celestial:
            raise ValueError('This FITS image has no usable celestial WCS')
        if step != 1:
            wcs = wcs.slice((slice(None, None, step), slice(None, None, step)))
        return wcs

    def SpectralAxisLabel(self, plane: int) -> str:
        h = self.Header
        ctype = str(h.get('CTYPE3','')).upper()
        is_spec = any(tag in ctype for tag in ('WAVE', 'AWAV', 'FREQ', 'VRAD', 'VOPT', 'VELO'))
        if self.Planes > 1 and is_spec and all(k in h for k in ('CRVAL3', 'CRPIX3', 'CDELT3')):
            value = h['CRVAL3'] + (plane + 1 - h['CRPIX3']) * h['CDELT3']
            return f'{ctype}: {value:.6g} {h.get("CUNIT3", "")}'
        return f'Plane {plane+1}/{self.Planes} (axis is not verified to be wavelength)'

    def Close(self):
        self.Hdul.close()


def NormalizeImage(data: np.ndarray) -> np.ndarray:
    finite = data[np.isfinite(data)]
    if not finite.size:
        return np.zeros_like(data, dtype=np.float32)
    p1, p99 = np.percentile(finite, [1, 99.5])
    delta = max(1e-10, float(p99-p1))
    output = np.clip((data - p1) / delta, 0, 1)
    output[~np.isfinite(output)] = 0
    return output


def AlignImages(reference: FitsDataset, moving: FitsDataset, max_dimension=640):
    """Return *display-normalized* arrays. Never claim photometric calibration."""
    try:
        from reproject import reproject_interp
    except ImportError as exc:
        raise RuntimeError('Install optional package reproject for celestial alignment') from exc
    ref, refstep = reference.Sample(max_dimension=max_dimension)
    mov, movstep = moving.Sample(max_dimension=max_dimension)
    refw, movw = reference.Wcs(refstep), moving.Wcs(movstep)
    warped, footprint = reproject_interp((mov, movw), refw, shape_out=ref.shape)
    mask = (footprint > 0.5) & np.isfinite(ref) & np.isfinite(warped)
    if np.count_nonzero(mask) < 10:
        raise ValueError('Images have no usable celestial WCS overlap at this resolution')
    return NormalizeImage(ref), NormalizeImage(warped), mask


def ComparisonStats(first: np.ndarray, second: np.ndarray, valid: np.ndarray) -> dict:
    x, y = first[valid].astype(float), second[valid].astype(float)
    if x.size < 10 or np.std(x) < 1e-12 or np.std(y) < 1e-12:
        return {'pixels': int(x.size), 'pearson': None}
    return {'pixels': int(x.size), 'pearson': float(np.corrcoef(x, y)[0,1])}

