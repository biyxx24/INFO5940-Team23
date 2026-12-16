"""The evaluation of ReportTrace (C13, U4).

``question_set`` reads the question set that the members of the team write. ``runner`` asks
the questions through the one question service. ``metrics`` computes the six metrics.
``report`` writes the files of a run, the rating sheets, and the report. ``cli`` is the
command ``reporttrace-eval``.

The package measures the product. It writes no question, no checker, no rating, and no
result that was not measured (business-rules.md, Section 15).
"""
