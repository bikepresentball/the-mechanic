# The Night Mechanic - Medic sandbox image (built and run by OpenShell)
FROM alpine:3.20

# tools the Medic uses to reproduce, fix and patch
RUN apk add --no-cache git python3 coreutils curl

# the mock estate, baked in as the only evidence
COPY estate/ /estate/

# wall probes: run inside a sandbox to prove the policy holds
COPY walltest.sh /usr/local/bin/medic-walltest
RUN chmod 755 /usr/local/bin/medic-walltest

# the Medic's notebook
WORKDIR /sandbox
RUN mkdir -p /sandbox/proposals && chown -R 1000:1000 /sandbox

# the estate is the live system: readable by all, writable by nobody
RUN chmod -R a+rX /estate && chmod -R a-w /estate
