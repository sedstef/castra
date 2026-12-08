# Jenkins controller for Castra: official LTS image + the plugins from
# plugins.txt, baked in at build time.
#
# plugins.txt lists only the plugins we use directly, each pinned to a
# version. Their dependencies are not pinned: jenkins-plugin-cli resolves
# them to the latest version compatible with this Jenkins core when the image
# is built. Built and pushed by the Ansible role `jenkins`; the image tag is a
# hash of this directory, so a changed file gives a new image.
FROM docker.io/jenkins/jenkins:2.580.3-jdk25@sha256:4d85f6cf5a8939647921564952d12a5a761f32a3bc520c2f4e5c3cafa7ea660f

COPY --chown=jenkins:jenkins plugins.txt /usr/share/jenkins/ref/plugins.txt
# plugins-installed.txt: every plugin in the image with the version that was
# resolved, for traceability (`podman run --rm --entrypoint cat <image>
# /usr/share/jenkins/ref/plugins-installed.txt`)
RUN jenkins-plugin-cli --plugin-file /usr/share/jenkins/ref/plugins.txt --latest true \
 && jenkins-plugin-cli --list 2>&1 | sed -n '/^Installed plugins:/,/^$/p' \
      > /usr/share/jenkins/ref/plugins-installed.txt
