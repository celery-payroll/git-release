import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import unittest

import git

sys.dont_write_bytecode = True

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "git-release")


def loadScript():
    """
    Loads the extension-less git-release script as a module.
    """
    loader = importlib.machinery.SourceFileLoader("git_release", SCRIPT)
    spec = importlib.util.spec_from_loader("git_release", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


gitRelease = loadScript()


class GetCurrentReleaseTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = git.Repo.init(self.tmp.name)
        with self.repo.config_writer() as config:
            config.set_value("user", "name", "Test")
            config.set_value("user", "email", "test@example.com")
            config.set_value("commit", "gpgsign", "false")
            config.set_value("tag", "gpgsign", "false")
        self.day = 0

    def tearDown(self):
        self.repo.close()
        self.tmp.cleanup()

    def commitAndTag(self, *tagNames):
        """
        Makes a commit one day after the previous one and tags it with each name.
        Explicit dates keep the order stable however fast the test runs.

        :param tagNames: Names of the tags to put on the new commit.
        """
        self.day += 1
        date = "2024-01-%02dT12:00:00" % self.day
        commit = self.repo.index.commit("commit %d" % self.day, author_date=date, commit_date=date)
        for tagName in tagNames:
            self.repo.create_tag(tagName, ref=commit)

    def currentRelease(self):
        """
        Returns what git-release reads as the current release of the test repository.
        """
        return gitRelease.getCurrentRelease(self.repo.tags)

    def test_skips_newer_tag_that_is_not_a_release(self):
        self.commitAndTag("v0.3.0")
        self.commitAndTag("contract/v0.2.0")

        self.assertEqual("v0.3.0", self.currentRelease())
        self.assertEqual("v0.3.1", gitRelease.getNextRelease(self.currentRelease()))

    def test_starts_from_v0_0_0_when_only_other_tags_exist(self):
        self.commitAndTag("contract/v0.2.0")
        self.commitAndTag("latest")

        self.assertEqual("v0.0.0", self.currentRelease())
        self.assertEqual("v0.0.1", gitRelease.getNextRelease(self.currentRelease()))

    def test_starts_from_v0_0_0_without_tags(self):
        self.commitAndTag()

        self.assertEqual("v0.0.0", self.currentRelease())

    def test_takes_newest_release_tag_by_commit_date(self):
        self.commitAndTag("v1.0.9")
        self.commitAndTag("v1.0.10")
        self.commitAndTag("v1.0.2")

        self.assertEqual("v1.0.2", self.currentRelease())

    def test_counts_four_part_tag_as_release(self):
        self.commitAndTag("v1.2.3")
        self.commitAndTag("v1.2.3.4")

        self.assertEqual("v1.2.3.4", self.currentRelease())
        self.assertEqual("v1.2.4", gitRelease.getNextRelease(self.currentRelease()))

    def test_skips_tags_that_almost_look_like_releases(self):
        self.commitAndTag("v0.1.0")
        for tagName in ["1.2.3", "v1.2", "v1.2.3-rc1", "release/v1.2.3", "v1.2.3.4.5"]:
            with self.subTest(tag=tagName):
                self.commitAndTag(tagName)
                self.assertEqual("v0.1.0", self.currentRelease())


if __name__ == "__main__":
    unittest.main()
