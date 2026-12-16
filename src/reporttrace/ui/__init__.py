"""The web page of ReportTrace (C12, U4).

The page talks to the backend over HTTP only. Of the product it imports nothing but its own
modules and the schemas of the API (BR-U4-6, BR-U4-99). This package imports nothing by
itself, so that tests can load its pure modules without starting a page.
"""
