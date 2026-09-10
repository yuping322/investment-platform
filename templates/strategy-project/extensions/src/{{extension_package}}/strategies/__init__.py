"""Strategy namespace package.

This package's dotted path is what `[project.entry-points."{{core_package}}.strategies"]`
in extensions/pyproject.toml points at. core's discovery module scans only
this package's *direct* children; it never recurses into a strategy
package's own subdirectories.
"""
