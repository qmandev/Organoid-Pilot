"""C5r deviation: compile 3DCellScope's vendored StarDist extensions for Linux. The repository ships only Windows
.pyd binaries, and its process/setup.py (upstream StarDist's) names a 'stardist' folder that is 'stardist_elise'
here. numpy.get_include() replaces numpy.distutils' get_numpy_include_dirs() (same directory), because
numpy 1.23's distutils breaks setuptools 82, which the unpinned environment has. Same extensions, sources, flags and OpenMP handling as that setup.py; only the folder name differs.
Run from process/: python build_stardist_elise.py build_ext --inplace"""
from glob import glob
from os import path
import numpy
from setuptools import Extension, setup
from setuptools.command.build_ext import build_ext

class build_ext_openmp(build_ext):
    def build_extension(self, ext):
        a, b = list(ext.extra_compile_args), list(ext.extra_link_args)
        try:
            ext.extra_compile_args += ['-fopenmp']; ext.extra_link_args += ['-fopenmp']
            super().build_extension(ext)
        except Exception:
            print('compiling with OpenMP support failed, re-trying without')
            ext.extra_compile_args, ext.extra_link_args = a, b
            super().build_extension(ext)

pkg = 'stardist_elise'
qhull_root = path.join(pkg, 'lib', 'qhull_src', 'src')
qhull_src = sorted(glob(path.join(qhull_root, '*', '*.c*')))[::-1]
common = [f'{pkg}/lib/utils.cpp']
setup(name='stardist_elise_ext', cmdclass={'build_ext': build_ext_openmp}, ext_modules=[
    Extension(f'{pkg}.lib.stardist2d', sources=[f'{pkg}/lib/stardist2d.cpp', f'{pkg}/lib/clipper.cpp'] + common,
              extra_compile_args=['-std=c++11'], include_dirs=[numpy.get_include()]),
    Extension(f'{pkg}.lib.stardist3d', sources=[f'{pkg}/lib/stardist3d.cpp', f'{pkg}/lib/stardist3d_impl.cpp'] + common + qhull_src,
              extra_compile_args=['-std=c++11'], include_dirs=[numpy.get_include()] + [qhull_root]),
])
