

import pytest
from lxml import etree
from pydantic import ValidationError

from wirecloud.commons.utils.template.base import TemplateParseException
from wirecloud.commons.utils.template.parsers import xml as xml_parser
from wirecloud.commons.utils.template.parsers.xml import (
    WIRECLOUD_TEMPLATE_NS,
    ApplicationMashupTemplateParser,
)
from wirecloud.commons.utils.template.schemas.macdschemas import (
    MACDWidget,
    MACDWidgetContents,
    MACType,
)
from wirecloud.platform.wiring.schemas import WiringVisualDescription


def _mk_widget_info():
    return MACDWidget(
        type=MACType.widget,
        vendor="acme",
        name="w",
        version="1.0.0",
        contents=MACDWidgetContents(src="index.html"),
        widget_width="1",
        widget_height="1",
    )


def test_xml_parser_helper_error_paths(monkeypatch):
    xml_parser._ = lambda text: text
    parser = ApplicationMashupTemplateParser(f'<widget xmlns="{WIRECLOUD_TEMPLATE_NS}" vendor="acme" name="w" version="1.0.0"><details/></widget>')

    with pytest.raises(TemplateParseException, match="Missing details element"):
        parser.get_xpath("t:details", etree.Element("root"), required=True)

    with pytest.raises(TemplateParseException, match="Missing required field"):
        parser._get_field("t:title", etree.Element("root"), required=True)


def test_xml_parser_mashup_wiring_error_paths(monkeypatch):
    xml_parser._ = lambda text: text
    parser = ApplicationMashupTemplateParser(
        f'<mashup xmlns="{WIRECLOUD_TEMPLATE_NS}" vendor="acme" name="m" version="1.0.0"><details/><structure/></mashup>'
    )
    parser._component_description = etree.Element("details")
    parser._parse_basic_info()
    parser._parse_workspace_info()
    assert parser._info.wiring.version == "2.0"

    # A resource with no layouts/screensizes/position/rendering at all simply has no stored
    # layouts (it is auto-placed by the client) instead of raising
    parser2 = ApplicationMashupTemplateParser(
        f'<mashup xmlns="{WIRECLOUD_TEMPLATE_NS}" vendor="acme" name="m" version="1.0.0">'
        '<details/><structure><tab name="t"><resource id="r" vendor="acme" name="w" version="1.0.0"/></tab></structure>'
        '</mashup>'
    )
    parser2._component_description = etree.Element("details")
    parser2._parse_basic_info()
    parser2._parse_workspace_info()
    assert parser2._info.tabs[0].resources[0].layouts == {}


def test_xml_parser_extra_branches_and_getters(monkeypatch):
    xml_parser._ = lambda text: text

    parser = ApplicationMashupTemplateParser(
        f'<widget xmlns="{WIRECLOUD_TEMPLATE_NS}" vendor="acme" name="w" version="1.0.0">'
        "<details/>"
        "<preferences><preference name='p' type='list'><option name='a' value='1'/></preference></preferences>"
        "<wiring/>"
        "<contents src='index.html'/>"
        "<rendering width='1' height='1' layout='0'/>"
        "</widget>"
    )
    parser._component_description = etree.Element("details")
    parser._parse_basic_info()
    parser._parse_component_preferences()
    assert parser._info.preferences[0].options[0].label == "a"

    assert parser.get_resource_type() == MACType.widget
    assert parser.get_resource_name() == "w"
    assert parser.get_resource_vendor() == "acme"
    assert parser.get_resource_version() == "1.0.0"

    parser_ver1 = ApplicationMashupTemplateParser(
        f'<mashup xmlns="{WIRECLOUD_TEMPLATE_NS}" vendor="acme" name="m" version="1.0.0">'
        "<details/>"
        "<structure>"
        "<tab name='t'><resource id='r' vendor='acme' name='w' version='1.0.0' title='t' layout='0'>"
        "<screensizes><screensize id='0' moreOrEqual='0' lessOrEqual='-1'><position x='1' y='2' z='1'/>"
        "<rendering width='1' height='1'/></screensize></screensizes>"
        "</resource></tab>"
        "<wiring version='1.0'/>"
        "</structure>"
        "</mashup>"
    )
    parser_ver1._component_description = etree.Element("details")
    parser_ver1._parse_basic_info()
    with pytest.raises(TemplateParseException, match=r"Only wiring version 2\.0"):
        parser_ver1._parse_workspace_info()

    parser_bad_version = ApplicationMashupTemplateParser(
        f'<mashup xmlns="{WIRECLOUD_TEMPLATE_NS}" vendor="acme" name="m" version="1.0.0">'
        "<details/>"
        "<structure>"
        "<tab name='t'><resource id='r' vendor='acme' name='w' version='1.0.0' title='t' layout='0'>"
        "<position x='1' y='2' z='1'/><rendering width='1' height='1' layout='0'/>"
        "</resource></tab>"
        "<wiring version='3.0'/>"
        "</structure>"
        "</mashup>"
    )
    parser_bad_version._component_description = etree.Element("details")
    parser_bad_version._parse_basic_info()
    with pytest.raises(TemplateParseException, match="Invalid wiring version"):
        parser_bad_version._parse_workspace_info()

    # Legacy <screensizes> parses fine without any 'layout' attribute on <resource> (that
    # attribute, and the requirement for it, no longer exist). No screenSizes preference is
    # present anywhere, so the effective value is 'legacy default' and the single old
    # screensize's converted layout is remapped to the new default desktop screen size id.
    parser_legacy_screensizes = ApplicationMashupTemplateParser(
        f'<mashup xmlns="{WIRECLOUD_TEMPLATE_NS}" vendor="acme" name="m" version="1.0.0">'
        "<details/>"
        "<structure><tab name='t'><resource id='r' vendor='acme' name='w' version='1.0.0' title='t'>"
        "<screensizes><screensize id='0' moreOrEqual='0' lessOrEqual='-1'><position x='1' y='2' z='1'/>"
        "<rendering width='1' height='1'/></screensize></screensizes>"
        "</resource></tab></structure>"
        "</mashup>"
    )
    parser_legacy_screensizes._component_description = etree.Element("details")
    parser_legacy_screensizes._parse_basic_info()
    parser_legacy_screensizes._parse_workspace_info()
    from wirecloud.commons.utils.template.base import default_desktop_screen_size_id
    legacy_layouts = parser_legacy_screensizes._info.tabs[0].resources[0].layouts
    assert set(legacy_layouts) == {str(default_desktop_screen_size_id())}

    # A tab with a real, custom multi-interval screenSizes preference keeps the legacy
    # screensize's own id instead of remapping it
    parser_custom_screensizes = ApplicationMashupTemplateParser(
        f'<mashup xmlns="{WIRECLOUD_TEMPLATE_NS}" vendor="acme" name="m" version="1.0.0">'
        "<details/>"
        "<structure><tab name='t'>"
        '<preferencevalue name="screenSizes" '
        'value=\'[{"id": 4, "moreOrEqual": 0, "lessOrEqual": 767}, {"id": 8, "moreOrEqual": 768, "lessOrEqual": -1}]\'/>'
        "<resource id='r' vendor='acme' name='w' version='1.0.0' title='t'>"
        "<screensizes><screensize id='8' moreOrEqual='0' lessOrEqual='-1'><position x='1' y='2' z='1'/>"
        "<rendering width='1' height='1'/></screensize></screensizes>"
        "</resource></tab></structure>"
        "</mashup>"
    )
    parser_custom_screensizes._component_description = etree.Element("details")
    parser_custom_screensizes._parse_basic_info()
    parser_custom_screensizes._parse_workspace_info()
    custom_layouts = parser_custom_screensizes._info.tabs[0].resources[0].layouts
    assert set(custom_layouts) == {"8"}
    assert parser_custom_screensizes._info.tabs[0].preferences["screenSizes"] == (
        '[{"id": 4, "moreOrEqual": 0, "lessOrEqual": 767}, {"id": 8, "moreOrEqual": 768, "lessOrEqual": -1}]'
    )

    # New <layouts> format takes precedence and needs no 'layout' attribute either
    parser_new_layouts = ApplicationMashupTemplateParser(
        f'<mashup xmlns="{WIRECLOUD_TEMPLATE_NS}" vendor="acme" name="m" version="1.0.0">'
        "<details/>"
        "<structure><tab name='t'><resource id='r' vendor='acme' name='w' version='1.0.0' title='t'>"
        "<layouts><layout screensize='0' x='1' y='2' w='3' h='4' visible='false' "
        "dock='bottom' dockmode='overlay' dockopen='true'/></layouts>"
        "</resource></tab></structure>"
        "</mashup>"
    )
    parser_new_layouts._component_description = etree.Element("details")
    parser_new_layouts._parse_basic_info()
    parser_new_layouts._parse_workspace_info()
    new_layout = parser_new_layouts._info.tabs[0].resources[0].layouts["0"]
    assert new_layout.x == 1 and new_layout.y == 2 and new_layout.w == 3 and new_layout.h == 4
    assert new_layout.visible is False
    assert new_layout.dock == "bottom"
    assert new_layout.dock_mode == "overlay"
    assert new_layout.dock_open is True

    parser_err = ApplicationMashupTemplateParser(f'<widget xmlns="{WIRECLOUD_TEMPLATE_NS}" vendor="acme" name="w" version="1.0.0"><details/></widget>')
    parser_err._parsed = False
    parser_err._info = _mk_widget_info()
    monkeypatch.setattr(
        parser_err,
        "_parse_extra_info",
        lambda: (_ for _ in ()).throw(ValidationError.from_exception_data("X", [])),
    )
    with pytest.raises(TemplateParseException, match="Invalid template"):
        parser_err.get_resource_info()

    parser_err._parsed = True
    assert parser_err.get_resource_info() == parser_err._info


def test_xml_parser_init_dispatch_and_cached_info(monkeypatch):
    xml_parser._ = lambda text: text

    parser_widget = ApplicationMashupTemplateParser(f'<widget xmlns="{WIRECLOUD_TEMPLATE_NS}" vendor="acme" name="w" version="1.0.0"><details/><wiring/><contents src="i.html"/><rendering width="1" height="1"/></widget>')
    called = {"widget": 0, "operator": 0, "mashup": 0, "translations": 0}
    monkeypatch.setattr(parser_widget, "_parse_widget_info", lambda: called.__setitem__("widget", called["widget"] + 1))
    monkeypatch.setattr(parser_widget, "_parse_operator_info", lambda: called.__setitem__("operator", called["operator"] + 1))
    monkeypatch.setattr(parser_widget, "_parse_workspace_info", lambda: called.__setitem__("mashup", called["mashup"] + 1))
    monkeypatch.setattr(parser_widget, "_parse_translation_catalogue", lambda: called.__setitem__("translations", called["translations"] + 1))
    parser_widget._component_description = etree.Element("details")
    parser_widget._parse_basic_info()
    parser_widget._parse_extra_info()
    assert called["widget"] == 1
    assert called["operator"] == 0
    assert called["mashup"] == 0
    assert called["translations"] == 1
    assert parser_widget.get_resource_info() == parser_widget._info

    parser_op = ApplicationMashupTemplateParser(
        f'<operator xmlns="{WIRECLOUD_TEMPLATE_NS}" vendor="acme" name="o" version="1.0.0"><details/><wiring/></operator>'
    )
    flags = {"w": 0, "o": 0, "m": 0, "t": 0}
    monkeypatch.setattr(parser_op, "_parse_widget_info", lambda: flags.__setitem__("w", flags["w"] + 1))
    monkeypatch.setattr(parser_op, "_parse_operator_info", lambda: flags.__setitem__("o", flags["o"] + 1))
    monkeypatch.setattr(parser_op, "_parse_workspace_info", lambda: flags.__setitem__("m", flags["m"] + 1))
    monkeypatch.setattr(parser_op, "_parse_translation_catalogue", lambda: flags.__setitem__("t", flags["t"] + 1))
    parser_op._component_description = etree.Element("details")
    parser_op._parse_basic_info()
    parser_op._parse_extra_info()
    assert flags == {"w": 0, "o": 1, "m": 0, "t": 1}

    parser_m = ApplicationMashupTemplateParser(
        f'<mashup xmlns="{WIRECLOUD_TEMPLATE_NS}" vendor="acme" name="m" version="1.0.0"><details/><structure/></mashup>'
    )
    monkeypatch.setattr(parser_m, "_parse_widget_info", lambda: flags.__setitem__("w", flags["w"] + 1))
    monkeypatch.setattr(parser_m, "_parse_operator_info", lambda: flags.__setitem__("o", flags["o"] + 1))
    monkeypatch.setattr(parser_m, "_parse_workspace_info", lambda: flags.__setitem__("m", flags["m"] + 1))
    monkeypatch.setattr(parser_m, "_parse_translation_catalogue", lambda: flags.__setitem__("t", flags["t"] + 1))
    parser_m._component_description = etree.Element("details")
    parser_m._parse_basic_info()
    parser_m._parse_extra_info()
    assert flags["m"] >= 1


def test_xml_unknown_type_branches(monkeypatch):
    xml_parser._ = lambda text: text
    xp = ApplicationMashupTemplateParser(f'<widget xmlns="{WIRECLOUD_TEMPLATE_NS}" vendor="acme" name="w" version="1.0.0"><details/></widget>')
    xp._type = "other"
    xp._component_description = etree.Element("details")
    with pytest.raises(AttributeError):
        xp._parse_basic_info()
    xp._info = _mk_widget_info()
    monkeypatch.setattr(xp, "_parse_translation_catalogue", lambda: None)
    xp._parse_extra_info()


def test_xml_parser_remaining_branch_paths(monkeypatch):
    xml_parser._ = lambda text: text

    parser_view = ApplicationMashupTemplateParser(f'<mashup xmlns="{WIRECLOUD_TEMPLATE_NS}" vendor="acme" name="m" version="1.0.0"><details/><structure/></mashup>')
    target = WiringVisualDescription()
    visual = etree.fromstring(
        f'<visualdescription xmlns="{WIRECLOUD_TEMPLATE_NS}">'
        '<component id="w1" type="widget"><sources/><targets/></component>'
        '<component id="o1" type="operator"><position x="1" y="2"/><sources/><targets/></component>'
        '<component id="x1" type="other"><sources/><targets/></component>'
        '</visualdescription>'
    )
    parser_view._parse_wiring_component_view_info(target, visual)
    assert "w1" in target.components.widget
    assert "o1" in target.components.operator

    parser_wiring = ApplicationMashupTemplateParser(
        f'<mashup xmlns="{WIRECLOUD_TEMPLATE_NS}" vendor="acme" name="m" version="1.0.0">'
        "<details/><structure><wiring version='2.0'/></structure></mashup>"
    )
    parser_wiring._component_description = etree.Element("details")
    parser_wiring._parse_basic_info()
    parser_wiring._parse_wiring_info()
    assert parser_wiring._info.wiring.version == "2.0"

    parser_widget_v2 = ApplicationMashupTemplateParser(
        f'<widget xmlns="{WIRECLOUD_TEMPLATE_NS}" vendor="acme" name="w" version="1.0.0">'
        "<macversion>2</macversion><details/><wiring/><contents src='index.html'/>"
        "<rendering width='1' height='1'/><scripts><script src='a.js'/></scripts>"
        "</widget>"
    )
    parser_widget_v2._component_description = etree.Element("details")
    parser_widget_v2._parse_basic_info()
    parser_widget_v2._parse_widget_info()
    assert parser_widget_v2._info.js_files == ["a.js"]

    parser_widget_v1 = ApplicationMashupTemplateParser(
        f'<widget xmlns="{WIRECLOUD_TEMPLATE_NS}" vendor="acme" name="w" version="1.0.0">'
        "<macversion>1</macversion><details/><wiring/><contents src='index.html'/>"
        "<rendering width='1' height='1'/>"
        "</widget>"
    )
    parser_widget_v1._component_description = etree.Element("details")
    parser_widget_v1._parse_basic_info()
    parser_widget_v1._parse_widget_info()
    assert parser_widget_v1._info.js_files == []

    parser_op_v1 = ApplicationMashupTemplateParser(
        f'<operator xmlns="{WIRECLOUD_TEMPLATE_NS}" vendor="acme" name="o" version="1.0.0">'
        "<macversion>1</macversion><details/><wiring/><scripts><script src='o.js'/></scripts>"
        "</operator>"
    )
    parser_op_v1._component_description = etree.Element("details")
    parser_op_v1._parse_basic_info()
    parser_op_v1._parse_operator_info()
    assert parser_op_v1._info.entrypoint is None

    parser_op_v2_no_entry = ApplicationMashupTemplateParser(
        f'<operator xmlns="{WIRECLOUD_TEMPLATE_NS}" vendor="acme" name="o" version="1.0.0">'
        "<macversion>2</macversion><details/><wiring/><scripts><script src='o.js'/></scripts>"
        "</operator>"
    )
    parser_op_v2_no_entry._component_description = etree.Element("details")
    parser_op_v2_no_entry._parse_basic_info()
    parser_op_v2_no_entry._parse_operator_info()
    assert parser_op_v2_no_entry._info.entrypoint is None
