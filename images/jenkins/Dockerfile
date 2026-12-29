# Jenkins controller for Castra: official LTS image + plugins, baked in at
# build time.
#
# plugins.txt       the plugins we use directly, pinned (edit this one)
# plugins.lock.txt  all plugins with their dependencies, pinned; generated from
#                   plugins.txt by update-lock.sh, the build installs only these
#
# Built and pushed by the Ansible role `jenkins`; the image tag is a hash of
# these files, so a changed file gives a new image.
FROM docker.io/jenkins/jenkins:2.580.3-jdk25@sha256:4d85f6cf5a8939647921564952d12a5a761f32a3bc520c2f4e5c3cafa7ea660f

COPY --chown=jenkins:jenkins plugins.txt plugins.lock.txt /usr/share/jenkins/ref/
# Fails if plugins.txt was changed without updating the lock file, or if the
# installed plugins are not exactly the locked ones.
RUN cd /usr/share/jenkins/ref \
 && for plugin in $(grep -v '^#' plugins.txt); do \
      grep -qxF "$plugin" plugins.lock.txt \
        || { echo "$plugin is not in plugins.lock.txt, run images/jenkins/update-lock.sh"; exit 1; }; \
    done \
 && jenkins-plugin-cli --plugin-file plugins.lock.txt --latest false \
 && grep -v '^#' plugins.lock.txt | sort > /tmp/locked \
 && jenkins-plugin-cli --list 2>&1 | sed -n '/^Installed plugins:/,/^$/p' | sed 1d | grep . | tr ' ' ':' | sort > /tmp/installed \
 && diff /tmp/locked /tmp/installed \
 && rm /tmp/locked /tmp/installed
