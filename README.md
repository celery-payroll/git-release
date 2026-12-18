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
