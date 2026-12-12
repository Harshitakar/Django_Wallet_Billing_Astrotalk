#!/usr/bin/env python
import os
import sys


def run_management_command():
    """Run the Django management command supplied on the command line."""
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    run_management_command()
