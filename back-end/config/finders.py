import os

from django.contrib.staticfiles.finders import FileSystemFinder


class FrontendFinder(FileSystemFinder):
    """No Windows, o Django procura prefixos com barra invertida e o WhiteNoise usa URLs."""

    def find_location(self, root, path, prefix=None):
        return super().find_location(root, path.replace("/", os.sep), prefix)
