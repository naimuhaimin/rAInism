"""e5: sensitivity (demand and price factors). OPTIONAL: run only if the student asks (BLUEPRINT P4);
not in the default experiment list. Running it stops with a clear message instead of half-built results."""
TITLE = "Sensitivity (optional, not run)"
RAW = "e5"


def run(ctx):
    raise NotImplementedError("e5 (sensitivity) runs only if the student asks for it (BLUEPRINT P4)")


def report(ctx):
    return {}, ""
