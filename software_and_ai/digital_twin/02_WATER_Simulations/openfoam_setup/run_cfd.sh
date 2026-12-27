#!/usr/bin/env bash
# =============================================================================
# Symbiotic Factory — OpenFOAM WATER Module Mesh & Run Script
# =============================================================================
#
#                        *** STUB — THIS CASE CANNOT RUN ***
#
# This directory holds only run_cfd.sh and system/controlDict. A runnable
# OpenFOAM case also needs, at minimum:
#   system/blockMeshDict, system/fvSchemes, system/fvSolution,
#   system/snappyHexMeshDict, constant/ (phaseProperties, momentumTransport,
#   g, thermophysicalProperties) and an initial time directory 0/ with the
#   alpha, U and p_rgh fields.
# None of those are committed, so blockMesh below fails immediately. No CFD
# result in the documentation came from this case; the k_La mass-transfer
# coefficient has never been computed here.
# =============================================================================
# Generates the 3D mesh from the helical stator STL and runs the CFD case.
#
# Prerequisites:
#   - OpenFOAM v2312+ installed
#   - OpenSCAD (to export helical_stator.stl)
#   - Source OpenFOAM: source /opt/openfoam/etc/bashrc
#
# Usage: bash run_cfd.sh
# =============================================================================

set -e

CASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STATOR_SCAD="../../../../02_WATER_Cycloreactor/hardware/helical_stator.scad"
STATOR_STL="$CASE_DIR/constant/triSurface/helical_stator.stl"

echo "============================================================"
echo "  SYMBIOTIC FACTORY — OpenFOAM Cycloreactor CFD Pipeline"
echo "============================================================"

echo "STUB: this case is incomplete (see the header of this script)." >&2
echo "      Missing at least: system/blockMeshDict, system/fvSchemes," >&2
echo "      system/fvSolution, constant/* and the 0/ field directory." >&2
exit 1

# Step 1: Generate STL from OpenSCAD (if available)
if command -v openscad &> /dev/null; then
    echo "[1/4] Generating STL from OpenSCAD..."
    mkdir -p "$CASE_DIR/constant/triSurface"
    openscad -o "$STATOR_STL" "$STATOR_SCAD"
else
    echo "[1/4] OpenSCAD not found. Please manually export helical_stator.stl"
    echo "       and place it at: $STATOR_STL"
fi

# Step 2: Generate base mesh
echo "[2/4] Generating base hex mesh with blockMesh..."
cd "$CASE_DIR"
blockMesh

# Step 3: Snap mesh to STL geometry
if [ -f "$STATOR_STL" ]; then
    echo "[3/4] Snapping mesh to helical stator geometry..."
    snappyHexMesh -overwrite
else
    echo "[3/4] Skipping snappyHexMesh (no STL found)"
fi

# Step 4: Run the solver
echo "[4/4] Running multiphaseEulerFoam..."
multiphaseEulerFoam

echo ""
echo "============================================================"
echo "  ✅ CFD simulation complete!"
echo "  Post-process with: paraFoam or foamToVTK"
echo "============================================================"
