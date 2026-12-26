import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "."

// Light of the profile being edited; the drawn mouse shows the result right away
ColumnLayout {
    id: page
    required property var backend
    readonly property var light: backend.light
    readonly property var options: backend.lightOptions
    readonly property color tone: light.color

    // The sliders keep their own position: grey has no hue, so it cannot be derived from the colour.
    property real hue: 0
    property real saturation: 1
    readonly property color mixed: Qt.hsva(hue, saturation, 1, 1)

    function follow() {
        if (hueSlider.pressed || saturationSlider.pressed || Qt.colorEqual(mixed, tone)) return
        if (tone.hsvHue >= 0) hue = tone.hsvHue
        saturation = tone.hsvSaturation
    }
    onToneChanged: follow()
    Component.onCompleted: follow()

    spacing: 10

    Text {
        text: "Light"
        color: Theme.text
        font { pixelSize: 22; weight: Font.DemiBold }
    }
    Text {
        Layout.fillWidth: true
        visible: page.backend.profileCount > 1
        text: "Every profile has its own light, so the colour tells you which one is in use."
        color: Theme.dim
        font.pixelSize: 13
        wrapMode: Text.Wrap
    }

    GridLayout {
        Layout.fillWidth: true
        Layout.topMargin: 8
        columns: 3
        columnSpacing: 8
        rowSpacing: 8
        uniformCellWidths: true
        Repeater {
            model: page.options.effects
            Tile {
                required property var modelData
                Layout.fillWidth: true
                glyph: modelData.code
                text: modelData.label
                on: page.light.effect === modelData.code
                onClicked: page.backend.setEffect(modelData.code)
            }
        }
    }

    ColumnLayout {
        visible: page.light.hasColor
        spacing: 10
        Heading { text: "Colour" }
        RowLayout {
            spacing: 0
            Repeater {
                model: ["#ff0000", "#ff6a00", "#ffd000", "#00ff00", "#00ffc8", "#00a2ff", "#0000ff",
                        "#9d00ff", "#ff00aa", "#ffffff"]
                AbstractButton {
                    id: swatch
                    required property string modelData
                    Layout.fillWidth: true
                    implicitHeight: 34
                    Accessible.name: "Colour " + modelData
                    onClicked: page.backend.setColor(modelData)
                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                    contentItem: Item {
                        Rectangle {
                            anchors.centerIn: parent
                            width: 32; height: 32; radius: 16
                            visible: page.light.color === swatch.modelData || swatch.visualFocus
                            color: "transparent"
                            border { width: 2; color: Theme.ink }
                        }
                        Rectangle {
                            anchors.centerIn: parent
                            width: swatch.hovered ? 25 : 23; height: width; radius: width / 2
                            color: swatch.modelData
                            border { width: 1; color: "#40000000" }
                        }
                    }
                }
            }
        }
        Slide {
            id: hueSlider
            Layout.fillWidth: true
            Accessible.name: "Hue"
            value: page.hue
            knob: Qt.hsva(page.hue, 1, 1, 1)
            onMoved: { page.hue = value; page.backend.setColor(String(page.mixed)) }
            track: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: "#ff0000" }
                GradientStop { position: 1 / 6; color: "#ffff00" }
                GradientStop { position: 2 / 6; color: "#00ff00" }
                GradientStop { position: 3 / 6; color: "#00ffff" }
                GradientStop { position: 4 / 6; color: "#0000ff" }
                GradientStop { position: 5 / 6; color: "#ff00ff" }
                GradientStop { position: 1; color: "#ff0000" }
            }
        }
        Slide {
            id: saturationSlider
            Layout.fillWidth: true
            Accessible.name: "Colour strength"
            value: page.saturation
            knob: page.mixed
            onMoved: { page.saturation = value; page.backend.setColor(String(page.mixed)) }
            track: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: "#ffffff" }
                GradientStop { position: 1; color: Qt.hsva(page.hue, 1, 1, 1) }
            }
        }
        RowLayout {
            Text {
                Layout.fillWidth: true
                text: "Colour code"
                color: Theme.text
                font.pixelSize: 14
            }
            TextField {
                id: code
                implicitWidth: 104
                implicitHeight: 36
                text: page.light.color
                color: Theme.text
                font.pixelSize: 14
                horizontalAlignment: Text.AlignHCenter
                validator: RegularExpressionValidator { regularExpression: /#?[0-9a-fA-F]{6}/ }
                Accessible.name: "Colour code"
                background: Rectangle {
                    radius: 10; color: Theme.card
                    border { width: code.activeFocus ? 2 : 1
                             color: code.activeFocus ? Theme.dim : Theme.line }
                }
                onEditingFinished: {
                    page.backend.setColor(text)
                    text = Qt.binding(() => page.light.color)
                }
            }
        }
    }

    ColumnLayout {
        visible: page.light.effect !== "off"
        spacing: 10
        Heading { text: "Brightness" }
        Segments {
            Layout.fillWidth: true
            implicitHeight: 38
            labels: page.options.brightnessLevels === 3 ? ["Low", "Medium", "High"]
                  : Array.from({length: page.options.brightnessLevels}, (_, i) => String(i + 1))
            current: page.light.brightness - 1
            onChosen: index => page.backend.setBrightness(index + 1)
        }
    }

    ColumnLayout {
        visible: page.light.hasSpeed
        spacing: 6
        Heading { text: "Speed" }
        Slide {
            Layout.fillWidth: true
            Accessible.name: "Speed"
            from: 1; to: page.options.speedLevels; stepSize: 1
            snapMode: Slide.SnapAlways
            value: page.light.speed
            onMoved: page.backend.setSpeed(value)
        }
        RowLayout {
            Text { Layout.fillWidth: true; text: "Slow"; color: Theme.dim; font.pixelSize: 12 }
            Text { text: "Fast"; color: Theme.dim; font.pixelSize: 12 }
        }
    }
}
