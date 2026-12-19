"""Cadastral shadows: built-up land outside the registered distribution network.

Modules
-------
config      load the YAML configuration and resolve paths relative to it
poles       poles with registered customers, rebuilt from the public BDGD (ANEEL)
occupation  built-up land U(x) from MapBiomas on an equal-area grid
coverage    cadastral zone C(x) from pole buffers and shadow S(x) = U and not C
validation  capture curves, AUC, random baseline and substation bootstrap
"""
from pathlib import Path

__version__ = "1.0.0"
PLOT_STYLE = str(Path(__file__).with_name("plot_style.mplstyle"))
