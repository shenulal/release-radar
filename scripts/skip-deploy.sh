#!/bin/sh
# Vercel runs this before each deployment ("ignoreCommand" in vercel.json) and reads the exit code:
#   0  skip the deployment     1  build it     anything else  the deployment is marked as failed
#
# The hourly check commits only docs/data.json and docs/version.json, and the live site reads those
# two files straight from GitHub, so a commit that changes nothing else needs no deployment.
#
# Vercel clones only the newest few commits. After a run of data commits the last deployed commit is
# no longer in that clone and there is nothing to compare with: the site is then built, which is
# always safe and gives the next comparisons a recent commit to start from. Every other doubt is
# settled the same way, so this script never ends with a code that fails the deployment.

base="${VERCEL_GIT_PREVIOUS_SHA:-HEAD^}"

if ! git cat-file -e "${base}^{commit}" 2>/dev/null; then
  echo "The last deployed commit (${base}) is not in this clone: building."
  exit 1
fi

if git diff --quiet "$base" HEAD -- . ':(exclude)docs/data.json' ':(exclude)docs/version.json'; then
  echo "Only the hourly release data changed since ${base}: skipping this deployment."
  exit 0
fi

echo "Files other than the hourly release data changed since ${base}: building."
exit 1
