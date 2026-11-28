cmake_minimum_required(VERSION 3.16.3...3.19.7 FATAL_ERROR)

project(SlicerOrganoidAnalysis)

# Provisional name and metadata (OrganoidProject.md §12.4): the repository owner,
# licence and maintainer are not decided; nothing here is published.
set(EXTENSION_HOMEPAGE "")
set(EXTENSION_CATEGORY "Quantification")
set(EXTENSION_CONTRIBUTORS "SlicerOrganoidAnalysis contributors (provisional)")
set(EXTENSION_DESCRIPTION "Calibrated measurement of organoid nuclei and cells from 3D label maps, with refusals and provenance sidecars.")
set(EXTENSION_ICONURL "")
set(EXTENSION_SCREENSHOTURLS "")
set(EXTENSION_DEPENDS "NA")

find_package(Slicer REQUIRED)
include(${Slicer_USE_FILE})

add_subdirectory(OrganoidMeasure)

include(${Slicer_EXTENSION_GENERATE_CONFIG})
include(${Slicer_EXTENSION_CPACK})
