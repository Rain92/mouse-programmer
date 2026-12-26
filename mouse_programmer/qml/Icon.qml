import QtQuick
import QtQuick.Shapes

// Line icons on a 24 x 24 grid
Item {
    id: icon
    property string name
    property color color: "black"
    property real size: 22
    property real weight: 1.7

    readonly property string mouse: "M12 3a6 6 0 0 1 6 6v6a6 6 0 0 1-12 0V9a6 6 0 0 1 6-6z"
    readonly property string speaker: "M4 9.500v5h3.500L12 18.500v-13L7.5 9.500z"
    readonly property string tab: "M4 6h16v13H4zM4 6V5h7v1"
    readonly property var paths: ({
        "back": "M20 12H5M11 6l-6 6 6 6",
        "forward": "M4 12h15M13 6l6 6-6 6",
        "left": mouse + "M12 3v7H6", "right": mouse + "M12 3v7h6", "middle": mouse + "M12 7v4",
        "fire": "M12 6a6 6 0 1 0 0 12a6 6 0 1 0 0-12zM12 3v5M12 16v5M3 12h5M16 12h5",
        "chevron-up": "M7 14.5l5-5 5 5", "chevron-down": "M7 9.5l5 5 5-5",
        "scroll-up": "M12 20V5M6 11l6-6 6 6", "scroll-down": "M12 4v15M6 13l6 6 6-6",
        "play-pause": "M4 6l9 6-9 6zM17 6v12M21 6v12",
        "previous-track": "M19 6l-10 6 10 6zM5 6v12", "next-track": "M5 6l10 6-10 6zM19 6v12",
        "volume-down": speaker + "M15.5 9.500a3.6 3.6 0 0 1 0 5",
        "volume-up": speaker + "M15.5 9.500a3.6 3.6 0 0 1 0 5M18 7a7.2 7.2 0 0 1 0 10",
        "mute": speaker + "M16 10l4.5 4.500M20.5 10L16 14.5",
        "dpi-up": "M12 4a8 8 0 1 0 0 16a8 8 0 1 0 0-16zM12 8.500v7M8.5 12h7",
        "dpi-down": "M12 4a8 8 0 1 0 0 16a8 8 0 1 0 0-16zM8.5 12h7",
        "dpi-cycle": "M19.5 12a7.5 7.5 0 1 1-2.5-5.600M17.5 3v4h-4",
        "profile-next": "M12 4l8 4-8 4-8-4zM4 12l8 4 8-4M4 16l8 4 8-4",
        "off": "M12 4a8 8 0 1 0 0 16a8 8 0 1 0 0-16zM6.4 6.400l11.2 11.2",
        "copy": "M9 9h10v11H9zM15 9V4H5v11h4",
        "cut": "M7 15a2.5 2.5 0 1 0 0 5a2.5 2.5 0 1 0 0-5zM17 15a2.5 2.5 0 1 0 0 5a2.5 2.5 0 1 0 0-5zM8.3 15.300L16 4M15.7 15.300L8 4",
        "paste": "M8.5 5H6v15h12V5h-2.500M8.5 3.500h7v4h-7z",
        "undo": "M8 5L4 9l4 4M4 9h10.500a5 5 0 0 1 0 10H11",
        "redo": "M16 5l4 4-4 4M20 9H9.500a5 5 0 0 0 0 10H13",
        "select-all": "M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4M9 9h6v6H9z",
        "save": "M4 4h12l4 4v12H4zM8 4v5h7V4M8 20v-6h8v6",
        "find": "M10.5 4a6.5 6.5 0 1 0 0 13a6.5 6.5 0 1 0 0-13zM20 20l-4.9-4.9",
        "screenshot": "M4 8h4l1.5-2.500h5L16 8h4v11H4zM12 10.300a3 3 0 1 0 0 6a3 3 0 1 0 0-6z",
        "new-tab": tab + "M12 10v5M9.5 12.500h5", "close-tab": tab + "M10 10.500l4 4M14 10.500l-4 4",
        "reopen-tab": tab + "M9 10.500h4a2 2 0 0 1 0 4h-2.500M10.5 9L9 10.500l1.5 1.5",
        "next-tab": tab + "M8.5 12.500h7M13 10l2.5 2.500L13 15",
        "switch-window": "M4 4h11v9H4zM9 16v4h11v-9h-2",
        "close-window": "M4 5h16v14H4zM4 9h16M10 12l4 4M14 12l-4 4",
        "keys": "M4 5h6v6H4zM14 5h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z",
        "light": "M12 8a4 4 0 1 0 0 8a4 4 0 1 0 0-8zM12 2.500v2M12 19.500v2M2.5 12h2M19.5 12h2M5.3 5.300l1.4 1.400M17.3 17.300l1.4 1.400M18.7 5.300l-1.4 1.400M6.7 17.300l-1.4 1.4",
        "pointer": "M6 4l12.5 8.5-5.6 1L16 19l-2.5 1.2-3-5.600L6 18z",
        "more": "M5.5 12h.01M12 12h.01M18.5 12h.01",
        "record": "M12 7a5 5 0 1 0 0 10a5 5 0 1 0 0-10z",
        "solid": "M12 5a7 7 0 1 0 0 14a7 7 0 1 0 0-14zM12 9a3 3 0 1 0 0 6a3 3 0 1 0 0-6z",
        "breathing": "M2.5 12c3-8 6.3-8 9.5 0s6.5 8 9.5 0",
        "blinking": "M13 3L5.5 13.500H11L10 21l8-11h-6z",
        "rainbow": "M3 18a9 9 0 0 1 18 0M6.5 18a5.5 5.5 0 0 1 11 0M10 18a2 2 0 0 1 4 0"
    })

    implicitWidth: size
    implicitHeight: size

    Shape {
        width: 24; height: 24
        scale: icon.size / 24
        transformOrigin: Item.TopLeft
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeColor: icon.color
            strokeWidth: icon.name === "more" ? 3 : icon.weight
            fillColor: icon.name === "record" ? icon.color : "transparent"
            capStyle: ShapePath.RoundCap
            joinStyle: ShapePath.RoundJoin
            PathSvg { path: icon.paths[icon.name] ?? "" }
        }
    }
}
