#!/usr/bin/env python3
"""Teach the upstream Linux prep step to drop __ptrauth's Apple-only fourth argument.

iOS 27 kernel headers spell a null-authenticating signed pointer as

    __ptrauth(ptrauth_key_process_independent_data, 1,
              ptrauth_string_discriminator(type), "authenticates-null-values")

The trailing string is an Apple clang extension. Upstream clang (the Linux
toolchain builds one from llvm-project) accepts one to three arguments and
refuses the header with

    error: '__ptrauth' qualifier must take between 1 and 3 arguments

Dropping the argument keeps the same key and discriminator, so the signed
pointer layout equals the three-argument form the iOS 17 headers already use;
only the "authenticate null values" codegen hint is lost, which does not change
the ABI.

The rewrite has to run inside the kernel build, after prepare-xnu-source.py has
materialised the fakeroot headers and before any compile, so it is injected into
the Linux-only prepare step (scripts/linux/prepare-xnu.py, run from the build
tree) rather than into a workflow step that runs earlier.

    python3 scripts/patch-linux-ptrauth.py <path to scripts/linux/prepare-xnu.py>
"""
from pathlib import Path
import sys

MARKER = 'fix_ptrauth_null'

HELPER = '''def fix_ptrauth_null():
    # iOS 27 headers pass __ptrauth a fourth argument, "authenticates-null-values", which only
    # Apple clang accepts; upstream clang takes one to three arguments. Dropping it keeps the key
    # and discriminator, so the signed-pointer layout is unchanged.
    for base in (XNU, FAKEROOT):
        for path in base.rglob('os/base.h'):
            text = path.read_text()
            if ', "authenticates-null-values")' in text:
                path.write_text(text.replace(', "authenticates-null-values")', ')'))
                info(f'ptrauth: removed the fourth __ptrauth argument in {path}')


'''

ANCHOR = 'def rewrite_sources():\n'


def patch(path):
    target = Path(path)
    text = target.read_text()
    if MARKER in text:
        print(f'{target}: already patched')
        return 0
    if ANCHOR not in text:
        print(f'{target}: anchor "{ANCHOR.strip()}" not found', file=sys.stderr)
        return 1
    text = text.replace(ANCHOR, HELPER + ANCHOR + f'    {MARKER}()\n', 1)
    target.write_text(text)
    print(f'{target}: injected {MARKER}() into rewrite_sources()')
    return 0


if __name__ == '__main__':
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    sys.exit(patch(sys.argv[1]))
