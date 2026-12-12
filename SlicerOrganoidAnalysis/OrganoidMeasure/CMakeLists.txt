set(MODULE_NAME OrganoidMeasure)

set(MODULE_PYTHON_SCRIPTS
  ${MODULE_NAME}.py
  OrganoidMeasureLib/__init__.py
  OrganoidMeasureLib/__main__.py
  OrganoidMeasureLib/calibration.py
  OrganoidMeasureLib/convert.py
  OrganoidMeasureLib/export.py
  OrganoidMeasureLib/labels.py
  OrganoidMeasureLib/measures.py
  OrganoidMeasureLib/mesh.py
  OrganoidMeasureLib/nrrd.py
  OrganoidMeasureLib/omezarr.py
  OrganoidMeasureLib/timeseries.py
  )

set(MODULE_PYTHON_RESOURCES
  )

slicerMacroBuildScriptedModule(
  NAME ${MODULE_NAME}
  SCRIPTS ${MODULE_PYTHON_SCRIPTS}
  RESOURCES ${MODULE_PYTHON_RESOURCES}
  WITH_GENERIC_TESTS
  )

if(BUILD_TESTING)
  slicer_add_python_unittest(SCRIPT ${MODULE_NAME}.py)
endif()
