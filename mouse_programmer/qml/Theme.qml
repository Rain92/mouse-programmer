pragma Singleton
import QtQuick

// Neutral greys on purpose: the only colour in the window is the light of the mouse.
QtObject {
    readonly property bool dark: Qt.styleHints.colorScheme === Qt.ColorScheme.Dark

    // side panel, follows the desktop
    readonly property color panel: dark ? "#1c2023" : "#f7f8f8"
    readonly property color card: dark ? "#282d31" : "#ffffff"
    readonly property color cardHover: dark ? "#32383d" : "#eceeef"
    readonly property color line: dark ? "#3a4147" : "#d8dcde"
    readonly property color text: dark ? "#f1f3f4" : "#171a1c"
    readonly property color dim: dark ? "#a1a9af" : "#5b646a"
    readonly property color ink: dark ? "#f1f3f4" : "#171a1c"      // main buttons, chosen options
    readonly property color inkText: dark ? "#171a1c" : "#ffffff"

    // the stage with the mouse is always dark
    readonly property color stageTop: "#1d2124"
    readonly property color stageBottom: "#0b0d0e"
    readonly property color stageText: "#f1f3f4"
    readonly property color stageDim: "#98a1a7"
    readonly property color changed: "#ffb454"
    readonly property color error: "#ff9b8f"

    function sentence(text) {
        return text.charAt(0).toUpperCase() + text.slice(1)
    }
}
