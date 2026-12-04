This directory contains sample files for the SedArchPostPro tools: the
results of the seven SedArch example models and parameter files (TOML) set up
for them.

  model                 grid (nodes)  time steps  sediment types
  aggradation           10 x 10       11          3
  atoll                 61 x 41       31          4
  carbonate_mound       61 x 41       21          3
  dispersion            61 x 41       101         4
  turbidite_fan         61 x 41       41          4
  vertical_tectonics    61 x 41       101         3
  fluvial_channels      160 x 100     48          4

All tools are one program: the first argument names the tool
(python -m sedarchpostpro alone lists them). Run from the folder that holds the
sedarchpostpro package (SedArchPostPro_v1). The commands for the dispersion
model (two sea-level cycles), with I=sedarchpostpro/input and
O=sedarchpostpro/output:

 > python -m sedarchpostpro crop        $I/dispersion.gridb $O/dispersion_crop.gridb 10 30 10 30
 > python -m sedarchpostpro avgmaps     $I/dispersion.gridb $O/dispersion_avgmaps.gridb 20 80
 > python -m sedarchpostpro rockprops   $I/dispersion.gridb $I/rockprops_parm.toml $O/dispersion_rockprops.gridb
 > python -m sedarchpostpro fitdepth    $I/dispersion.gridb $I/dispersion_fitdepth_parm.toml $O/dispersion_fitdepth.gridb
 > python -m sedarchpostpro wells       $O/dispersion_fitdepth.gridb $I/dispersion_wells_parm.toml $O/dispersion_wells.xyz
 > python -m sedarchpostpro mcstats     $O/dispersion_mcstats.gridb $I/dispersion.gridb $I/dispersion_run2.gridb
 > python -m sedarchpostpro regrid      $I/dispersion.gridb $I/regrid_parm.toml $O/dispersion_regrid.gslib
 > python -m sedarchpostpro modelexport $O/dispersion_rockprops.gridb $O/dispersion_modelexport.vts $O/dispersion_modelexport.nc
 > python -m sedarchpostpro gpmexport   $I/dispersion.gridb $O/dispersion_gpmexport.hdf5

The other models work the same way: replace "dispersion" with the model
name. Models with 3 sediment types use rockprops_3sed_parm.toml instead of
rockprops_parm.toml. mcstats is run for the dispersion model only.

The reference results are in sedarchpostpro/output: <model>_<tool>.<ext>.
python -m sedarchpostpro.verify runs all tools on all models into a temporary
folder and compares the results with them byte for byte (64 files);
python -m sedarchpostpro.verify --update writes the results into
sedarchpostpro/output instead.

wells uses the result of fitdepth, so run fitdepth first.
modelexport uses the result of rockprops (with porosity and permeability), so
run rockprops first. Open the .vts file (3D model) or the .nc file (NetCDF,
all time steps) in ParaView; a .pvd output name gives a ParaView time series
of 3D models (one .vts file per time step in <name>_vts/).
gpmexport writes the result as an HDF5 file in the layout of GPM results
(surfaces, sediment fractions, erosion, depth of deposition, slopes and the
other maps for every time step), the same file as File > Export > GPM HDF5
in the 3D viewer; it can also be opened with HDF5 tools such as h5dump or
HDFView. verify sets SOURCE_DATE_EPOCH=0, so the date in its HISTORY is fixed.
mcstats needs two or more result files (realizations) with the same grid
size and number of layers; here dispersion.gridb and dispersion_run2.gridb.
mcstats adds to an existing statistics file: delete
sedarchpostpro/output/dispersion_mcstats.gridb first to start again from these
two files.

Files (for each model <m>):
  <m>.gridb                   SedArch result of the example model
  <m>_fitdepth_parm.toml      present-day surfaces (present_top,
                              present_isopach) and overburden for fitdepth
  <m>_present_top.grid        present-day top surface (a dipping plane)
  <m>_present_isopach.grid    present-day isopach (mean deposit thickness)
  <m>_wells_parm.toml         wells: X and Y world coordinates of two
                              virtual wells
and
  dispersion_run2.gridb       a second realization of the dispersion model
                              (mcstats)
  rockprops_parm.toml         porosity and permeability of each pure
                              sediment type, 4 types (one [[sediment]] table
                              per type; must match the model)
  rockprops_3sed_parm.toml    the same for 3 sediment types
  regrid_parm.toml            property, multiplicity, cell thickness and
                              header type

These files are made from the example results by
sedarchpostpro/docs_src/make_inputs.py; it gives the same files on every run.
