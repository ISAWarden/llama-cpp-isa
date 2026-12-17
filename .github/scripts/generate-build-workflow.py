#!/usr/bin/env python3
"""Adapt the pinned upstream release jobs; requires PyYAML, used only in CI/dev."""
import argparse
import copy
from pathlib import Path
import sys
import yaml

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / '.github/workflows/release-builds.yml'


class Dumper(yaml.SafeDumper):
    pass


def string(dumper, value):
    return dumper.represent_scalar('tag:yaml.org,2002:str', value,
                                   style='|' if '\n' in value else None)


Dumper.add_representer(str, string)


def source_steps():
    return [
        {'name': 'Download patched source', 'uses': 'actions/download-artifact@v7',
         'with': {'name': 'patched-source', 'path': '${{ runner.temp }}/isa-source'}},
        {'name': 'Extract patched source', 'shell': 'bash',
         # Git Bash tar interprets a Windows drive colon as a remote host.
         # Let Bash handle both Windows paths, including the destination.
         'run': 'cd "$GITHUB_WORKSPACE"\ntar -xzf - < "$RUNNER_TEMP/isa-source/patched-source.tar.gz"'},
    ]


def replace_tag_reference(value):
    if isinstance(value, dict):
        return {key: replace_tag_reference(item) for key, item in value.items()}
    if isinstance(value, list):
        return [replace_tag_reference(item) for item in value]
    if isinstance(value, str):
        return value.replace('${{ needs.check-release.outputs.tag_name }}', '${{ inputs.tag }}')
    return value


def generate():
    upstream = yaml.safe_load((ROOT / 'llama.cpp/.github/workflows/release.yml').read_text())
    jobs = {}
    for name, original in upstream['jobs'].items():
        if name in ('check-release', 'release', 'ui-publish'):
            continue
        # Upstream's standalone zDNN job also requires a custom s390x runner.
        if str(original.get('runs-on', '')).endswith('-s390x'):
            continue
        if name == 'ui-build':
            job = yaml.safe_load((ROOT / 'llama.cpp/.github/workflows/ui-build.yml').read_text())['jobs']['build']
        else:
            job = copy.deepcopy(original)
        job.pop('if', None)
        needs = [n for n in job.pop('needs', []) if n != 'check-release']
        if needs:
            job['needs'] = needs
        job['permissions'] = {'contents': 'read'}
        # Allow the full Linux and Windows HIP GPU target sets to finish compiling.
        job['timeout-minutes'] = 360 if name in ('windows-rocm', 'ubuntu-24-rocm') else 180
        if name == 'windows-cuda':
            # The ARM64 cross-build of the full CUDA target can exceed three hours.
            job['timeout-minutes'] = "${{ matrix.arch == 'arm64' && 360 || 180 }}"
        if 'strategy' in job:
            job['strategy']['fail-fast'] = False
        if job.get('runs-on') == 'ubuntu-slim':
            job['runs-on'] = 'ubuntu-24.04'
        # s390x is an upstream custom runner, unavailable to ordinary forks.
        if name == 'ubuntu-cpu':
            job['strategy']['matrix']['include'] = [row for row in job['strategy']['matrix']['include']
                                                   if not row['os'].endswith('-s390x')]
        steps = []
        for step in job['steps']:
            step = replace_tag_reference(step)
            uses = step.get('uses', '')
            if uses.startswith('actions/checkout@'):
                steps.extend(source_steps())
            elif uses == './.github/actions/get-tag-name':
                steps.append({'name': 'Release identifier', 'id': 'tag', 'shell': 'bash',
                              'env': {'RELEASE_TAG': '${{ inputs.tag }}'},
                              'run': 'echo "name=$RELEASE_TAG" >> "$GITHUB_OUTPUT"'})
            elif uses == './.github/actions/ccache-clear':
                continue  # No cache deletion permissions needed in this project.
            elif name == 'ui-build' and step.get('id') == 'version':
                steps.append({'name': 'UI version', 'id': 'version', 'shell': 'bash',
                              'env': {'RELEASE_TAG': '${{ inputs.tag }}'},
                              'run': 'echo "ui_version=$RELEASE_TAG" >> "$GITHUB_OUTPUT"'})
            else:
                if name == 'ubuntu-24-rocm' and step.get('id') == 'cmake_build':
                    # The multi-GPU image can exceed 2 GiB. Keep host constants
                    # within x86-64 PC-relative reach of the code that uses them.
                    step['run'] = (
                        "echo 'SECTIONS { .hip_fatbin : { *(.hip_fatbin*) } } INSERT BEFORE .rodata;' "
                        "> ggml/src/ggml-hip/hip-layout.ld\n"
                        "echo 'target_link_options(ggml-hip PRIVATE "
                        "\"LINKER:-T,${CMAKE_CURRENT_SOURCE_DIR}/hip-layout.ld\")' "
                        ">> ggml/src/ggml-hip/CMakeLists.txt\n"
                    ) + step['run']
                if name == 'ubuntu-24-sycl' and step.get('name') == 'Dependencies':
                    # libssl-dev comes from Ubuntu. Hosted runner third-party
                    # package feeds can fail independently of the Ubuntu mirrors.
                    step['run'] = step['run'].replace(
                        'sudo apt-get update',
                        'sudo apt-get -o Dir::Etc::sourcelist=sources.list.d/ubuntu.sources '
                        '-o Dir::Etc::sourceparts=- update',
                    )
                if uses.startswith('android-actions/setup-android@'):
                    # The action defaults to the retired SDK "tools" package.
                    # Command-line tools are installed by the action; NDK follows.
                    step.setdefault('with', {})['packages'] = 'platform-tools'
                if uses.startswith('actions/upload-artifact@'):
                    step.setdefault('with', {})['if-no-files-found'] = 'error'
                    step['with']['retention-days'] = 7
                    step['with']['overwrite'] = True
                # CPU binaries are injected into Windows backend zips upstream.
                if name == 'windows-cpu' and step.get('id') == 'pack_artifacts':
                    steps.append({'name': 'Include license and provenance',
                                  'run': 'Copy-Item LICENSE build/bin/Release/\nCopy-Item -Recurse isa-release build/bin/Release/'})
                steps.append(step)
                if name == 'macos-cpu' and step.get('id') == 'cmake_build':
                    steps.append({
                        'name': 'Compile patched Metal shaders',
                        'if': "matrix.arch == 'arm64'",
                        'shell': 'bash',
                        'run': '''# Embedded shader sources are normally compiled only at runtime.
if ! xcrun --sdk macosx metal --version; then
  xcodebuild -downloadComponent MetalToolchain
fi
# Upstream generates one embedded source per kernel, including split FA kernels.
# Fail if the build did not produce embedded sources.
shopt -s failglob
for source in build/ggml/src/ggml-metal/autogenerated/ggml-metal-embed-*.metal; do
  kind=${source##*/}
  kind=${kind#ggml-metal-embed-}
  kind=${kind%.metal}
  xcrun --sdk macosx metal -std=metal3.0 -DGGML_METAL_EMBED_LIBRARY \\
    -c "$source" \\
    -o "$RUNNER_TEMP/isa-$kind.air"
  xcrun --sdk macosx metallib "$RUNNER_TEMP/isa-$kind.air" \\
    -o "$RUNNER_TEMP/isa-$kind.metallib"
done
''',
                    })
        job['steps'] = steps
        jobs[name] = job
    env = upstream['env']
    env['CMAKE_ARGS'] += (' -DCMAKE_BUILD_TYPE=Release'
                          ' -DLLAMA_BUILD_NUMBER=${{ github.run_number }}'
                          ' -DLLAMA_BUILD_COMMIT=isa-${{ github.sha }}')
    workflow = {'name': 'Release builds (generated)',
                'on': {'workflow_call': {'inputs': {'tag': {'required': True, 'type': 'string'}}}},
                'permissions': {'contents': 'read'}, 'env': env, 'jobs': jobs}
    return ('# Generated by .github/scripts/generate-build-workflow.py; do not edit.\n'
            '# Build recipes and local actions come from the pinned llama.cpp submodule (MIT).\n'
            + yaml.dump(workflow, Dumper=Dumper, sort_keys=False, width=120))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    generated = generate()
    if args.check:
        if not OUTPUT.exists() or OUTPUT.read_text() != generated:
            sys.exit('Release build workflow is stale; run .github/scripts/generate-build-workflow.py')
    else:
        OUTPUT.write_text(generated)
