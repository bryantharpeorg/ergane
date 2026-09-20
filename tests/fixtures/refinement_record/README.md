# Refinement-record fixtures

US2 exercises synthetic trios through real library, CLI and preflight seams.

The filesystem fixtures are generated under the test process's `tmp_path` so
that validation is observable against a disposable target/specs tree. This
directory reserves the US2 fixture namespace and documents that boundary; no
fixture here is installed into or mutated by validation.
