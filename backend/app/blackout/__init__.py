"""THE BLACKOUT bonus mission package: resilient wildfire intelligence under partial observability."""

GRID_SIZE = 64
NUM_CELLS = GRID_SIZE * GRID_SIZE  # 4096
CELL_SIZE_M = 100.0
STEP_MINUTES = 10
CHECKPOINT_STEPS = (18, 30, 42, 54, 66)
HORIZON_STEPS = (3, 6)
INITIAL_IGNITION_CELL = "C2015"
TARGETS = ("burning_now", "affected_now", "new_affected_3", "new_affected_6")
