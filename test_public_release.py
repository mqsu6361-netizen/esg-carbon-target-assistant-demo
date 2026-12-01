"""Exercise the public entry point and downloadable candidate report."""
from io import BytesIO
from zipfile import ZipFile

from streamlit.testing.v1 import AppTest


def main():
    app = AppTest.from_file("public_demo_app.py", default_timeout=60).run()
    assert not app.exception, [e.message for e in app.exception]
    app.switch_page("app_pages/builtin_cases.py").run()
    assert not app.exception, [e.message for e in app.exception]
    assert "使用教程与演示说明" in [item.value for item in app.header]
    assert "项目设置" not in [item.value for item in app.header]
    app.switch_page("app_pages/workspace.py").run()
    app.session_state["workspace_mode"] = "报告生成"
    app.run()
    assert not app.exception, [e.message for e in app.exception]
    app.selectbox(key="workbench_template").set_value("ESG 正式版候选报告")
    from user_workspace import load_confirmed_records
    app.multiselect(key="workbench_selected_records").set_value(load_confirmed_records()["candidate_id"].tolist())
    app.run()
    assert not app.button(key="workbench_generate").disabled
    app.button(key="workbench_generate").click().run()
    assert not app.exception, [e.message for e in app.exception]
    report = app.session_state["workbench_report"]
    with ZipFile(BytesIO(report["data"])) as archive:
        assert "word/document.xml" in archive.namelist()
    assert len(app.get("download_button")) >= 1
    app.button(key="workbench_release_package").click().run()
    assert not app.exception, [e.message for e in app.exception]
    with ZipFile(BytesIO(app.session_state["workbench_release_package_data"]["data"])) as archive:
        assert len(archive.namelist()) >= 7
    app.switch_page("app_pages/data_ingest.py").run()
    assert not app.get("file_uploader")
    assert not app.exception
    print("PASS: anonymous entry, report preview, DOCX download, ZIP download, upload disabled", flush=True)


if __name__ == "__main__":
    main()
