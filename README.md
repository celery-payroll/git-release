# git-release

### Install git python
``` bash
pip3 install gitpython
```

### Download from source
``` bash
cd /Users/<user>/repos
git clone https://github.com/wiebekn/git-release.git
cd git-release
```

### Make symlink so you can run it from everywhere
``` bash
ln -s git-release /usr/local/bin/git-release
```

### Copy template configfile to your project
``` bash
cp .gitrelease /Users/<user>/repos/myProject
```
### Usage
change .gitrelease to your needs
and run 
``` bash
git-release
```

### Release tags
Only tags of the form `vX.Y.Z` or `vX.Y.Z.W` count as releases. git-release takes
the one on the newest commit as the current release and offers the next one,
e.g. `v1.0.8` after `v1.0.7`. Other tags, such as `contract/v0.2.0`, are ignored.
A repository without a release tag starts from `v0.0.0`, so the first release
offered is `v0.0.1`.

### Up-to-date check
Before it asks for the new release, git-release runs `git fetch origin --tags` and
compares the source and target branch with `origin`. It stops with exit code 1,
without creating a branch, commit or tag, when:

- the fetch fails;
- a branch is behind its origin branch, e.g.
  `develop is 102 commits behind origin/develop. Pull first, then run git-release again.`;
- a branch has diverged from its origin branch.

A branch that is only ahead of origin is fine: the release pushes those commits.
A branch that is not on origin yet is also fine, so the first release of a
repository works.
