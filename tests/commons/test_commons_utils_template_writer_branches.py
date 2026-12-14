

from wirecloud.commons.utils.template.schemas.macdschemas import (
    MACDMashup,
    MACDMashupResource,
    MACDMashupResourceLayout,
    MACDMashupResourceProperty,
    MACDPreference,
    MACDProperty,
    MACDWidget,
    MACDWidgetContents,
    MACType,
)
from wirecloud.commons.utils.template.writers import xml as xml_writer
from wirecloud.platform.wiring.schemas import (
    WiringComponent,
    WiringComponents,
)


def _simple_widget():
    w = MACDWidget(
        type=MACType.widget,
        vendor="acme",
        name="w",
        version="1.0.0",
        macversion=2,
        contents=MACDWidgetContents(src="index.html"),
        widget_width="1",
        widget_height="1",
    )
    w.preferences = [
        MACDPreference(
            name="p",
            type="text",
            label="",
            description="",
            readonly=False,
            default="",
            value=None,
            secure=False,
            required=False,
            language=None,
            options=None,
        )
    ]
    w.properties = [
        MACDProperty(
            name="prop",
            type="text",
            label="",
            description="",
            default="",
            secure=False,
            multiuser=False,
        )
    ]
    w.js_files = ["app.js"]
    return w


def _simple_mashup():
    m = MACDMashup(type=MACType.mashup, vendor="acme", name="m", version="1.0.0")
    m.params = []
    m.embedded = []
    m.tabs = []
    return m


def test_xml_writer_false_paths_for_prefs_and_props():
    widget = _simple_widget()
    xml_text = xml_writer.write_xml_description(widget)
    assert "<preference" in xml_text
    assert "<variable" in xml_text

    mashup = _simple_mashup()
    resource = MACDMashupResource(
        id="r1",
        vendor="acme",
        name="w",
        version="1.0.0",
        title="t",
        readonly=False,
        layouts={
            "0": MACDMashupResourceLayout(
                x=0, y=0, w=1, h=1, dock="left", dock_mode="push", dock_open=True
            ),
            "2": MACDMashupResourceLayout(w=12, h=8, visible=False),
        },
        properties={"p": MACDMashupResourceProperty(value=None, readonly=False)},
        preferences={},
    )
    mashup.tabs = [type("T", (), {"name": "main", "title": "", "preferences": {}, "resources": [resource]})()]
    mashup.wiring.version = "2.0"

    xml_text2 = xml_writer.write_xml_description(mashup)
    assert "<resource" in xml_text2
    assert 'dock="left"' in xml_text2
    assert 'dockmode="push"' in xml_text2
    assert 'dockopen="true"' in xml_text2


def test_xml_writer_remaining_helper_branches():
    opts = type("O", (), {"name": None, "enabled": False, "people": [], "value": None})()
    assert xml_writer.process_option(opts, "enabled", type="unknown") is None

    root = xml_writer.etree.Element("root")
    xml_writer.add_attribute(opts, root, "enabled", attr_name="flag", type="boolean")
    assert root.get("flag") == "false"
    xml_writer.add_element(opts, root, "value")
    assert root.find("value") is None


def test_xml_writer_mashup_false_condition_branches():
    mashup = _simple_mashup()
    mashup.params = [
        type(
            "P",
            (),
            {
                "name": "p",
                "type": "text",
                "label": "",
                "description": "",
                "default": "",
                "readonly": False,
                "required": True,
                "value": None,
            },
        )()
    ]
    mashup.tabs = []
    doc = xml_writer.etree.Element("mashup")
    res = xml_writer.etree.Element("structure")
    xml_writer.write_mashup_tree(doc, res, mashup)
    assert doc.find("preferences") is not None

    mashup2 = _simple_mashup()
    mashup2.wiring.connections = [
        type(
            "C",
            (),
            {
                "readonly": False,
                "source": type("E", (), {"type": type("T", (), {"value": "widget"})(), "id": "1", "endpoint": "out"})(),
                "target": type("E", (), {"type": type("T", (), {"value": "operator"})(), "id": "2", "endpoint": "in"})(),
            },
        )()
    ]
    mashup2.wiring.operators = {}
    mashup2.wiring.visualdescription.components = WiringComponents(widget={"w": WiringComponent(collapsed=False, position=None, endpoints=None)}, operator={})
    mashup2.wiring.visualdescription.connections = []
    target = xml_writer.etree.Element("structure")
    xml_writer.write_mashup_wiring_tree(target, mashup2)
    assert target.find("wiring") is not None

    # readonly=true branch and component position/endpoints branches
    mashup2.wiring.connections = [
        type(
            "C2",
            (),
            {
                "readonly": True,
                "source": type("E", (), {"type": type("T", (), {"value": "widget"})(), "id": "1", "endpoint": "out"})(),
                "target": type("E", (), {"type": type("T", (), {"value": "operator"})(), "id": "2", "endpoint": "in"})(),
            },
        )()
    ]
    cmp = WiringComponent.model_validate({"collapsed": False, "position": {"x": 1, "y": 2}, "endpoints": {"source": ["s"], "target": ["t"]}})
    mashup2.wiring.visualdescription.components = WiringComponents(widget={"w": cmp}, operator={})
    target2 = xml_writer.etree.Element("structure")
    xml_writer.write_mashup_wiring_tree(target2, mashup2)
    assert "readonly=\"true\"" in xml_writer.etree.tostring(target2).decode()

