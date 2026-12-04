"""rockprops: layer thickness, depth of deposition, burial, porosity and
horizontal and vertical permeability of a SedArch result.

Porosity and permeability of mixtures are found from the values of the pure
sediment types (parameter file) with sorting and compaction, not by simple
interpolation."""
from __future__ import annotations

import sys

import numpy as np

from .gridio import (VERSION, Reader, param_file_text, ROCKPROPS,
                     copy_grid_file, F32)
from .result_model import ResultModel, find_thickness, empty
from .xmath import flog, fexp, fpow

USAGE = """\
Post processes a SedArch result file to calculate:
layer thicknesses, depth of deposition, overburden, porosity,
horizontal permeablity, vertical permeability
Porosities and permeabilities are approximate estimates.
Usage: sedarchpostpro rockprops sedarch_out.grid params.toml sedarch_post.grid
  sedarch_out.grid is the output of SedArch
  params.toml is a file containing parameters (see below)
  sedarch_post.grid is the output file
The params.toml file must contain, for each sediment type:
  porosity and permeability at the surface and at
  1000 m depth, and horizontal to vertical permeability ratio
These values must be for pure components (lab or literature): 
The program will calculate the values for mixtures,
  using an advanced algorithm that applies sorting and compaction
  (NOT simple interpolations)
Example parameter file : 
 [[sediment]]          # SED1
 porosity_0 = 0.40     # porosity (fraction) at deposition
 porosity_1000 = 0.15  # porosity (fraction) at 1000 m
 perm_0 = 1000         # horiz. permeability (mD) at deposition
 perm_1000 = 100       # horiz. permeability (mD) at 1000 m
 perm_ratio = 100      # permeability ratio (hor/vert) after burial

 [[sediment]]          # SED2
 porosity_0 = 0.18
 porosity_1000 = 0.05
 perm_0 = 200
 perm_1000 = 32
 perm_ratio = 100

 # ...etc., one [[sediment]] table per sediment type"""

ONE = F32(1)


def porosity_mix(por, fracs, diam, fmix=0.5):
    """Porosity of mixtures (arrays of fractions) from the porosities of the
    pure types, grains taken by decreasing diameter"""
    diam = np.asarray(diam, F32)
    isort = np.argsort(-diam, kind='stable')
    fmix = F32(fmix)
    p0 = F32(por[isort[0]])
    psp = (fracs[isort[0]] * p0) / F32(ONE - p0)
    with np.errstate(divide='ignore', invalid='ignore', over='ignore'):
        for i in range(1, len(por)):
            fi = fracs[isort[i]]
            pi = F32(por[isort[i]])
            rpsp = (psp * diam[isort[i]]) / diam[isort[i - 1]]
            apsp = (psp - rpsp) * fmix
            pspadded = (fi * pi) / F32(ONE - pi)
            tvladded = fi + pspadded
            surplus = (tvladded - apsp) / tvladded
            mixed = (psp - fi * (ONE - surplus)) + pspadded * surplus
            new = np.where(tvladded > apsp, mixed, psp - fi)
            psp = np.where(fi <= 0, psp, new).astype(F32)
        return (psp / (ONE + psp)).astype(F32)


def weighted_avg(vals, fracs):
    s = np.zeros(fracs[0].shape, F32)
    for v, f in zip(vals, fracs):
        s = s + F32(v) * f
    return s


def weighted_avg_h(vals, fracs):
    s = np.zeros(fracs[0].shape, F32)
    zero = np.zeros(fracs[0].shape, bool)
    with np.errstate(divide='ignore', invalid='ignore'):
        for v, f in zip(vals, fracs):
            v = F32(v)
            pos = f > 0
            if v <= 0:
                zero |= pos
                continue
            s = np.where(pos, s + f / v, s).astype(F32)
        h = (ONE / s).astype(F32)
    return np.where(zero, F32(0), h).astype(F32)


def perm_factors(por0, por1, per0, per1, diam):
    """(factor, exponent) arrays of perm = factor * por^exponent"""
    bad = (per0 <= 0) | (per1 <= 0) | (por0 <= 0) | (por1 <= 0) | \
        (diam <= 0) | (por0 == por1)
    safe = lambda a: np.where(bad, ONE, a)  # noqa: E731
    b0, b1 = flog(safe(per0)), flog(safe(per1))
    a0, a1 = flog(safe(por0)), flog(safe(por1))
    c = F32(2) * flog(safe(diam))
    da = a0 - a1
    with np.errstate(divide='ignore', invalid='ignore'):
        x1 = np.where(da == 0, F32(0), (b0 - b1) / da).astype(F32)
    x0 = np.where(da == 0, b0 - c, (b0 - a0 * x1) - c).astype(F32)
    factor = np.where(bad, F32(0), fexp(x0)).astype(F32)
    exponent = np.where(bad, F32(0), x1).astype(F32)
    return factor, exponent


def run(argv) -> int:
    print(f'Program: SedArchPostPro rockprops, {VERSION} - NO WARRANTY')
    if len(argv) != 4:
        print(USAGE)
        return 0
    in_path, parm_path, out_path = argv[1], argv[2], argv[3]

    reader = Reader(in_path)
    if not reader.ok:
        print(f"ERROR: Input file not found: '{in_path}'", file=sys.stderr)
        return -1
    print(f"Opening '{parm_path}'")
    okp, ptext = param_file_text(parm_path, ROCKPROPS)
    reader1 = Reader(parm_path, ptext)
    if not okp:
        if not parm_path:
            print('Parameter file not given', file=sys.stderr)
        else:
            print(f"ERROR: Parameter file 1: '{parm_path}' not found or "
                  'unable to open', file=sys.stderr)
            return -1

    sed_in = ResultModel()
    sed_in.read_all(reader, False)

    por0, por1000, perm0, perm1000, permratio = [], [], [], [], []
    for i in range(10):
        if i == 9:
            print('WARNING: Cannot use more than 9 sediment types')
            break
        n = str(i + 1)
        reader.reset()
        vals = []
        for name in ('POR' + n + '_0', 'POR' + n + '_1000', 'PERM' + n + '_0',
                     'PERM' + n + '_1000', 'PERMRATIO' + n):
            ok, v = reader1.read_float(name)
            if not ok:
                break
            vals.append(v)
        for lst, v in zip((por0, por1000, perm0, perm1000, permratio), vals):
            lst.append(v)
        if len(vals) < 5:
            break
    nsedp = len(permratio)
    del por0[nsedp:], por1000[nsedp:], perm0[nsedp:], perm1000[nsedp:]

    perm0v = list(perm0)
    perm1000v = [F32(p / r) for p, r in zip(perm1000, permratio)]

    print('         PORn_0  PORn_1000  PERMn_0 PERMn_1000 PERMRATIOn')
    for i in range(nsedp):
        print(f'SED{i + 1}: {por0[i]:9.3f} {por1000[i]:9.3f} '
              f'{perm0[i]:9.3f} {perm1000[i]:9.3f} {permratio[i]:9.3f}')
        if por0[i] <= por1000[i]:
            print(f'ERROR: in parameter file sediment {i + 1}\n'
                  '       POR0 must be greater than POR1000', file=sys.stderr)
        if perm0[i] <= perm1000[i]:
            print(f'ERROR: in parameter file sediment {i + 1}\n'
                  '       PERM0 must be greater than PERM1000',
                  file=sys.stderr)

    rhox = F32(1.67)  # Excess grain density over fluid
    g = F32(9.81)  # Gravitational acceleration
    k = F32(F32(F32(1000) * rhox) * g)
    ccoef = [F32(k / F32(flog(p0) - flog(p1)))
             for p0, p1 in zip(por0, por1000)]

    nsedi = len(sed_in.sed)
    if nsedp != nsedi:
        print(f'ERROR: Number of sediments in parameter file ({nsedp})\n'
              f'       does not agree with number of sediments in input '
              f'file ({nsedi})', file=sys.stderr)
        if nsedp < nsedi:
            return -1

    print('Processing: This may take many minutes...')
    msg = copy_grid_file(in_path, out_path)
    if msg:
        print(f'ERROR: {msg}', file=sys.stderr)
        return -1

    top = sed_in.top
    nlays = top.shape[2]
    sed_in.allocate_processed()
    thick = find_thickness(top)
    if thick is None:
        return -1
    sed_in.end_thick = thick
    diams = np.asarray(sed_in.seddiams, F32)

    for ilay in range(nlays):
        depo = F32(sed_in.sealevel[ilay]) - top[:, :, ilay]
        if not empty(sed_in.tectonics):
            depo = depo - sed_in.tectonics[:, :, ilay]
        sed_in.depo_level[:, :, ilay] = depo

        bur = np.zeros(top.shape[:2], F32) if ilay == 0 else \
            thick[:, :, ilay] / F32(2)
        for jlay in range(ilay + 1, nlays):
            bur = bur + thick[:, :, jlay]
        sed_in.burial[:, :, ilay] = bur

        fr = [sed_in.sed[i][:, :, ilay] for i in range(nsedi)]
        porval = porosity_mix(por0, fr, diams, 0.5)
        wccoef = weighted_avg(ccoef, fr)
        with np.errstate(divide='ignore', invalid='ignore'):
            arg = ((-rhox * bur) * g) / wccoef
        pordepth = (porval * fexp(arg)).astype(F32)
        sed_in.por[:, :, ilay] = pordepth

        por0mix = weighted_avg(por0, fr)
        por1000mix = weighted_avg(por1000, fr)
        perm0mix = weighted_avg(perm0, fr)
        perm1000mix = weighted_avg(perm1000, fr)
        diammix = weighted_avg(diams, fr)
        factor, exponent = perm_factors(por0mix, por1000mix, perm0mix,
                                        perm1000mix, diammix)
        sed_in.permh[:, :, ilay] = factor * fpow(pordepth, exponent)

        perm0mixv = weighted_avg_h(perm0v, fr)
        perm1000mixv = weighted_avg_h(perm1000v, fr)
        factor, exponent = perm_factors(por0mix, por1000mix, perm0mixv,
                                        perm1000mixv, diammix)
        sed_in.permv[:, :, ilay] = factor * fpow(pordepth, exponent)

    sed_in.write_all(out_path, True)
    print('Done')
    return 0
