"""Turn a UIAutomator XML dump into a list of elements, and search that list."""

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

_BOUNDS = re.compile(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]")


class ScreenParseError(ValueError):
    """The dump is not a valid UIAutomator hierarchy."""


class TargetError(LookupError):
    """A target matched no element, or more than one."""


@dataclass(frozen=True)
class UIElement:
    index: int  # position in the dump, unique within one screen
    text: str
    resource_id: str
    class_name: str
    package: str
    content_desc: str
    bounds: tuple[int, int, int, int]  # left, top, right, bottom
    clickable: bool
    enabled: bool
    focused: bool
    scrollable: bool

    @property
    def center(self) -> tuple[int, int]:
        left, top, right, bottom = self.bounds
        return (left + right) // 2, (top + bottom) // 2


def parse_screen(xml: str | bytes) -> list[UIElement]:
    """Return every node, including duplicates and nodes without text."""
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as error:
        raise ScreenParseError(f"invalid XML: {error}") from error
    if root.tag != "hierarchy":
        raise ScreenParseError(f"expected <hierarchy>, got <{root.tag}>")

    elements = []
    for index, node in enumerate(root.iter("node")):
        match = _BOUNDS.fullmatch(node.get("bounds", ""))
        if match is None:
            raise ScreenParseError(f"node {index} has bad bounds")
        left, top, right, bottom = (int(value) for value in match.groups())
        elements.append(
            UIElement(
                index=index,
                text=node.get("text", ""),
                resource_id=node.get("resource-id", ""),
                class_name=node.get("class", ""),
                package=node.get("package", ""),
                content_desc=node.get("content-desc", ""),
                bounds=(left, top, right, bottom),
                clickable=node.get("clickable") == "true",
                enabled=node.get("enabled") == "true",
                focused=node.get("focused") == "true",
                scrollable=node.get("scrollable") == "true",
            )
        )
    return elements


def find(elements: list[UIElement], **criteria: object) -> list[UIElement]:
    """Exact match on any UIElement field, e.g. find(screen, text="Apps")."""
    if not criteria:
        raise ValueError("give at least one criterion")
    unknown = set(criteria) - set(UIElement.__dataclass_fields__)
    if unknown:
        raise ValueError(f"unknown fields: {sorted(unknown)}")
    return [
        element
        for element in elements
        if all(getattr(element, name) == value for name, value in criteria.items())
    ]


def find_one(elements: list[UIElement], **criteria: object) -> UIElement:
    """Like find, but refuse to guess when the target is missing or ambiguous."""
    matches = find(elements, **criteria)
    if len(matches) != 1:
        raise TargetError(f"{len(matches)} elements match {criteria}")
    return matches[0]
