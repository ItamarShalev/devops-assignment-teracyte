"""The rule that decides whether a saved inference output may be used again."""

import json
from pathlib import Path

from scripts.run_local import models_in_outputs, output_is_valid

MODEL: str = "a" * 64
IMAGE: str = "b" * 64
OTHER: str = "c" * 64


def saved_output(folder: Path) -> tuple[Path, Path]:
    """Write one output and its record, as a finished run of image-001 leaves them."""
    inference: Path = folder / "inference.json"
    inputs: Path = folder / "inputs.json"
    inference.write_text(
        json.dumps({"experiment_id": "exp-1", "image_id": "image-001", "model_sha256": MODEL})
    )
    inputs.write_text(json.dumps({"image_sha256": IMAGE}))
    return inference, inputs


def test_same_experiment_image_and_model_is_valid(tmp_path: Path) -> None:
    inference, inputs = saved_output(tmp_path)
    assert output_is_valid(inference, inputs, "exp-1", "image-001", IMAGE, MODEL)


def test_another_image_content_is_not_valid(tmp_path: Path) -> None:
    inference, inputs = saved_output(tmp_path)
    assert not output_is_valid(inference, inputs, "exp-1", "image-001", OTHER, MODEL)


def test_another_model_is_not_valid(tmp_path: Path) -> None:
    inference, inputs = saved_output(tmp_path)
    assert not output_is_valid(inference, inputs, "exp-1", "image-001", IMAGE, OTHER)


def test_another_experiment_or_image_name_is_not_valid(tmp_path: Path) -> None:
    inference, inputs = saved_output(tmp_path)
    assert not output_is_valid(inference, inputs, "exp-2", "image-001", IMAGE, MODEL)
    assert not output_is_valid(inference, inputs, "exp-1", "image-002", IMAGE, MODEL)


def test_an_output_cut_in_the_middle_is_not_valid(tmp_path: Path) -> None:
    inference, inputs = saved_output(tmp_path)
    inference.write_text('{"experiment_id": "exp-1", "image_')
    assert not output_is_valid(inference, inputs, "exp-1", "image-001", IMAGE, MODEL)


def test_a_missing_record_is_not_valid(tmp_path: Path) -> None:
    inference, inputs = saved_output(tmp_path)
    inputs.unlink()
    assert not output_is_valid(inference, inputs, "exp-1", "image-001", IMAGE, MODEL)


def test_json_that_is_not_a_record_is_not_valid(tmp_path: Path) -> None:
    inference, inputs = saved_output(tmp_path)
    inference.write_text("null")
    assert not output_is_valid(inference, inputs, "exp-1", "image-001", IMAGE, MODEL)
    inference, inputs = saved_output(tmp_path)
    inputs.write_text("[]")
    assert not output_is_valid(inference, inputs, "exp-1", "image-001", IMAGE, MODEL)


def test_outputs_of_one_model_name_one_digest(tmp_path: Path) -> None:
    for image_id in ("image-001", "image-002"):
        (tmp_path / image_id).mkdir()
        (tmp_path / image_id / "inference.json").write_text(json.dumps({"model_sha256": MODEL}))
    assert models_in_outputs(tmp_path, ["image-001", "image-002"]) == {MODEL}


def test_outputs_of_two_models_name_two_digests(tmp_path: Path) -> None:
    for image_id, digest in (("image-001", MODEL), ("image-002", OTHER)):
        (tmp_path / image_id).mkdir()
        (tmp_path / image_id / "inference.json").write_text(json.dumps({"model_sha256": digest}))
    assert models_in_outputs(tmp_path, ["image-001", "image-002"]) == {MODEL, OTHER}
