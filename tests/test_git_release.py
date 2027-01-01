import importlib.machinery
import importlib.util
import os
import subprocess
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


class OriginTestCase(unittest.TestCase):
    """
    Base for tests that need a work repository with a bare origin next to it.
    Both branches start on one commit, pushed to origin.
    """

    pushInitialBranches = True

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.originPath = os.path.join(self.tmp.name, "origin.git")
        self.origin = git.Repo.init(self.originPath, bare=True)
        self.repo = git.Repo.init(os.path.join(self.tmp.name, "work"), initial_branch="develop")
        self.configure(self.repo)
        self.repo.create_remote("origin", self.originPath)
        configPath = os.path.join(self.repo.working_tree_dir, ".gitrelease")
        with open(configPath, "w") as configFile:
            configFile.write("[DEFAULT]\nsource = develop\ntarget = master\n")
        self.repo.index.add([".gitrelease"])
        self.repo.index.commit("initial commit")
        self.repo.git.branch("master")
        if self.pushInitialBranches:
            self.repo.git.push("origin", "develop", "master")
        self.other = None

    def tearDown(self):
        if self.other is not None:
            self.other.close()
        self.repo.close()
        self.origin.close()
        self.tmp.cleanup()

    def configure(self, repo):
        """
        Gives a test repository an identity and turns signing off.

        :param repo: The repository to configure.
        """
        with repo.config_writer() as config:
            config.set_value("user", "name", "Test")
            config.set_value("user", "email", "test@example.com")
            config.set_value("commit", "gpgsign", "false")
            config.set_value("tag", "gpgsign", "false")

    def commitLocally(self, branchName, count=1):
        """
        Adds commits to a branch of the work repository without pushing them.
        Leaves the work repository on develop.

        :param branchName: The branch to commit on.
        :param count: The number of commits to add.
        """
        self.repo.git.checkout(branchName)
        for number in range(count):
            self.repo.index.commit("local commit %d on %s" % (number + 1, branchName))
        self.repo.git.checkout("develop")

    def otherClone(self):
        """
        Returns a second clone of origin, standing in for a colleague.
        """
        if self.other is None:
            self.other = git.Repo.clone_from(
                self.originPath, os.path.join(self.tmp.name, "other"), branch="develop"
            )
            self.configure(self.other)
        return self.other

    def commitOnOrigin(self, branchName, count=1):
        """
        Adds commits to a branch on origin that the work repository does not have.

        :param branchName: The branch to commit on.
        :param count: The number of commits to add.
        """
        other = self.otherClone()
        other.git.checkout(branchName)
        for number in range(count):
            other.index.commit("origin commit %d on %s" % (number + 1, branchName))
        other.git.push("origin", branchName)


class GetBranchStatusTest(OriginTestCase):

    def status(self, branchName):
        """
        Returns the status of a branch after a fetch, as git-release reads it.

        :param branchName: The branch to compare with origin.
        """
        self.repo.git.fetch("origin")
        return gitRelease.getBranchStatus(self.repo, branchName)

    def test_equal_branch_is_not_behind_and_not_ahead(self):
        self.assertEqual((0, 0), self.status("develop"))

    def test_counts_commits_ahead_of_origin(self):
        self.commitLocally("develop", 2)

        self.assertEqual((0, 2), self.status("develop"))

    def test_counts_commits_behind_origin(self):
        self.commitOnOrigin("develop", 3)

        self.assertEqual((3, 0), self.status("develop"))

    def test_counts_both_sides_of_diverged_branch(self):
        self.commitOnOrigin("master", 2)
        self.commitLocally("master", 1)

        self.assertEqual((2, 1), self.status("master"))

    def test_has_no_status_for_branch_that_is_not_on_origin(self):
        self.repo.git.branch("local-only")

        self.assertIsNone(self.status("local-only"))

    def test_has_no_status_for_branch_that_is_only_on_origin(self):
        self.otherClone().git.checkout("-b", "origin-only")
        self.commitOnOrigin("origin-only")

        self.assertIsNone(self.status("origin-only"))


class ReleaseTestCase(OriginTestCase):
    """
    Base for tests that run the whole git-release script in the work repository.
    """

    def runRelease(self):
        """
        Runs git-release in the work repository and accepts the offered version.

        :returns: The finished process, with stdout and stderr in stdout.
        """
        return subprocess.run(
            [sys.executable, SCRIPT],
            cwd=self.repo.working_tree_dir,
            input="\n",
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=60,
        )

    def state(self):
        """
        Returns everything a stopped release must leave untouched.
        """
        return {
            "active": self.repo.active_branch.name,
            "branches": {head.name: head.commit.hexsha for head in self.repo.heads},
            "localTags": sorted(tag.name for tag in self.repo.tags),
            "originBranches": {head.name: head.commit.hexsha for head in self.origin.heads},
            "originTags": sorted(tag.name for tag in self.origin.tags),
        }

    def assertReleaseStopped(self, expectedMessage):
        """
        Runs git-release and checks that it stops with exit code 1 and changes nothing.

        :param expectedMessage: Text that the output must contain.
        """
        before = self.state()

        result = self.runRelease()

        self.assertEqual(1, result.returncode, result.stdout)
        self.assertIn(expectedMessage, result.stdout)
        self.assertNotIn("Give new Release", result.stdout)
        self.assertEqual(before, self.state())

    def assertReleased(self, tagName):
        """
        Runs git-release and checks that the release reached origin.

        :param tagName: The tag that the release must create.
        """
        result = self.runRelease()

        self.assertEqual(0, result.returncode, result.stdout)
        self.assertIn(tagName, [tag.name for tag in self.origin.tags])
        for branchName in ["develop", "master"]:
            self.assertEqual(
                self.repo.heads[branchName].commit.hexsha,
                self.origin.heads[branchName].commit.hexsha,
            )
        self.assertNotIn("release/" + tagName, [head.name for head in self.repo.heads])


class UpToDateCheckTest(ReleaseTestCase):

    def test_stops_when_source_branch_is_behind_origin(self):
        self.commitOnOrigin("develop", 3)

        self.assertReleaseStopped("develop is 3 commits behind origin/develop. Pull first")

    def test_stops_when_target_branch_is_behind_origin(self):
        self.commitOnOrigin("master", 1)

        self.assertReleaseStopped("master is 1 commit behind origin/master. Pull first")

    def test_stops_when_source_branch_has_diverged_from_origin(self):
        self.commitOnOrigin("develop", 2)
        self.commitLocally("develop", 1)

        self.assertReleaseStopped(
            "develop has diverged from origin/develop (2 behind, 1 ahead). Pull first"
        )

    def test_stops_when_target_branch_has_diverged_from_origin(self):
        self.commitOnOrigin("master", 1)
        self.commitLocally("master", 2)

        self.assertReleaseStopped(
            "master has diverged from origin/master (1 behind, 2 ahead). Pull first"
        )

    def test_names_both_branches_when_both_are_behind(self):
        self.commitOnOrigin("develop", 1)
        self.commitOnOrigin("master", 1)

        result = self.runRelease()

        self.assertEqual(1, result.returncode, result.stdout)
        self.assertIn("develop is 1 commit behind origin/develop", result.stdout)
        self.assertIn("master is 1 commit behind origin/master", result.stdout)

    def test_stops_when_fetch_fails(self):
        self.repo.remotes.origin.set_url(os.path.join(self.tmp.name, "missing.git"))

        self.assertReleaseStopped("git fetch origin failed")

    def test_releases_when_branches_equal_origin(self):
        self.assertReleased("v0.0.1")

    def test_releases_when_source_branch_is_ahead_of_origin(self):
        self.commitLocally("develop", 2)

        self.assertReleased("v0.0.1")

    def test_reads_current_release_from_tags_fetched_from_origin(self):
        other = self.otherClone()
        other.create_tag("v3.0.0")
        other.git.push("origin", "v3.0.0")

        self.assertReleased("v3.0.1")


class FirstReleaseTest(ReleaseTestCase):

    pushInitialBranches = False

    def test_releases_when_branches_are_not_on_origin_yet(self):
        self.assertReleased("v0.0.1")


if __name__ == "__main__":
    unittest.main()
