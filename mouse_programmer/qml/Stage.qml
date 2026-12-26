import QtQuick
import QtQuick.Shapes
import "."

// The mouse as seen from above, with the side buttons folded out and its light switched on
Rectangle {
    id: stage
    required property var backend
    property bool usable: false
    property bool animate: true
    property int selected: -1
    readonly property var buttons: backend.buttons
    signal keyChosen(int index)

    readonly property var light: backend.light
    readonly property bool lit: usable && light.effect !== "off"
    readonly property color glow: light.effect === "rainbow" ? Qt.hsva(hue, 0.85, 1, 1) : light.color
    readonly property real strength: lit
        ? pulse * (0.4 + 0.6 * Math.min(1, light.brightness / backend.lightOptions.brightnessLevels)) : 0
    readonly property int period: 6000 - 4800 * Math.min(1, (light.speed - 1)
                                                         / Math.max(1, backend.lightOptions.speedLevels - 1))
    property real pulse: 1
    property real hue: 0

    gradient: Gradient {
        GradientStop { position: 0; color: Theme.stageTop }
        GradientStop { position: 1; color: Theme.stageBottom }
    }
    onPeriodChanged: {
        for (const animation of [breathing, blinking, rainbow])
            if (animation.running) animation.restart()
    }

    SequentialAnimation {
        id: breathing
        running: stage.animate && stage.lit && stage.light.effect === "breathing"
        loops: Animation.Infinite
        onStopped: stage.pulse = 1
        NumberAnimation { target: stage; property: "pulse"; to: 0.12; duration: stage.period / 2
                          easing.type: Easing.InOutSine }
        NumberAnimation { target: stage; property: "pulse"; to: 1; duration: stage.period / 2
                          easing.type: Easing.InOutSine }
    }
    SequentialAnimation {
        id: blinking
        running: stage.animate && stage.lit && stage.light.effect === "blinking"
        loops: Animation.Infinite
        onStopped: stage.pulse = 1
        PropertyAction { target: stage; property: "pulse"; value: 1 }
        PauseAnimation { duration: stage.period / 3 }
        PropertyAction { target: stage; property: "pulse"; value: 0.05 }
        PauseAnimation { duration: stage.period / 3 }
    }
    NumberAnimation {
        id: rainbow
        target: stage; property: "hue"; from: 0; to: 1
        duration: stage.period * 2
        running: stage.animate && stage.lit && stage.light.effect === "rainbow"
        loops: Animation.Infinite
    }

    Item {
        id: drawing
        readonly property var owner: stage
        width: 772; height: 640
        anchors { centerIn: parent; verticalCenterOffset: 24 }
        scale: Math.min((stage.width - 40) / width, (stage.height - 130) / 520, 1.3)

        readonly property string body: "M600 82C627 68 670 70 696 92C718 112 722 160 724 205C726 250 720 285 726 325C733 375 754 405 750 455C745 525 682 568 602 568C515 568 442 530 432 458C426 410 446 380 450 330C454 290 448 250 451 205C454 160 462 112 484 92C510 70 574 68 600 82Z"
        readonly property string shell: "M604 86C626 74 659 76 680 96C702 118 706 170 705 215C704 265 701 300 706 345C712 395 724 430 714 475C701 530 657 556 614 556C584 556 569 530 567 490C565 440 573 400 569 350C565 295 535 260 523 205C514 165 510 120 523 98C539 76 582 74 604 86Z"
        readonly property string flank: "M560 100L76 100C38 100 18 120 16 156L10 490C10 534 32 554 74 554L560 554Z"
        // left edge, height and right edge of the thumb side where the side buttons sit
        readonly property var thumb: [[461, 248, 528], [460, 301, 550], [455, 354, 561], [448, 407, 561], [443, 460, 559]]

        // outline of a side button on the mouse; the outer ones look narrower, seen from above
        function smallKey(index) {
            const row = Math.floor(index / 3), column = index % 3, share = [0, 0.29, 0.62, 1]
            const point = (edge, at, dx, dy) => {
                const [left, y, right] = thumb[edge]
                return (left + (right - left) * share[at] + dx).toFixed(1) + " " + (y + dy)
            }
            return "M" + point(row, column, 4.5, 4.5) + "L" + point(row, column + 1, -4.5, 4.5)
                 + "L" + point(row + 1, column + 1, -4.5, -4.5) + "L" + point(row + 1, column, 4.5, -4.5) + "Z"
        }

        component Outline: Shape {
            preferredRendererType: Shape.CurveRenderer
        }
        component Line: ShapePath {
            fillColor: "transparent"
            strokeColor: stage.glow
            capStyle: ShapePath.RoundCap
            joinStyle: ShapePath.RoundJoin
        }

        Outline {  // light on the desk
            opacity: stage.strength * 0.5
            ShapePath {
                strokeWidth: -1
                fillGradient: RadialGradient {
                    centerX: 400; centerY: 330; focalX: 400; focalY: 330; centerRadius: 520
                    GradientStop { position: 0; color: Qt.alpha(stage.glow, 0.75) }
                    GradientStop { position: 0.55; color: Qt.alpha(stage.glow, 0.22) }
                    GradientStop { position: 1; color: Qt.alpha(stage.glow, 0) }
                }
                PathRectangle { x: -120; y: -190; width: 1040; height: 1040 }
            }
        }

        Outline {  // glowing seams, drawn wide and faint to narrow and bright
            opacity: stage.strength
            Line { strokeWidth: 30; strokeColor: Qt.alpha(stage.glow, 0.05); PathSvg { path: drawing.flank } }
            Line { strokeWidth: 14; strokeColor: Qt.alpha(stage.glow, 0.12); PathSvg { path: drawing.flank } }
            Line { strokeWidth: 5; strokeColor: Qt.alpha(stage.glow, 0.5); PathSvg { path: drawing.flank } }
            Line { strokeWidth: 34; strokeColor: Qt.alpha(stage.glow, 0.05); PathSvg { path: drawing.body } }
            Line { strokeWidth: 16; strokeColor: Qt.alpha(stage.glow, 0.12); PathSvg { path: drawing.body } }
            Line { strokeWidth: 6; strokeColor: Qt.alpha(stage.glow, 0.6); PathSvg { path: drawing.body } }
        }

        Outline {
            ShapePath {
                strokeColor: "#3b4247"; strokeWidth: 1.5
                fillGradient: LinearGradient {
                    x1: 0; y1: 90; x2: 0; y2: 576
                    GradientStop { position: 0; color: "#22272a" }
                    GradientStop { position: 1; color: "#121517" }
                }
                PathSvg { path: drawing.flank }
            }
            ShapePath {  // base with the grips
                strokeColor: "#4a5258"; strokeWidth: 1.5
                fillGradient: LinearGradient {
                    x1: 434; y1: 80; x2: 750; y2: 568
                    GradientStop { position: 0; color: "#2a2f33" }
                    GradientStop { position: 0.5; color: "#1a1e20" }
                    GradientStop { position: 1; color: "#121517" }
                }
                PathSvg { path: drawing.body }
            }
        }

        Outline {  // light on the rim and escaping between base and shell
            opacity: stage.strength
            Line { strokeWidth: 2; strokeColor: Qt.alpha(stage.glow, 0.55); PathSvg { path: drawing.body } }
            Line { strokeWidth: 16; strokeColor: Qt.alpha(stage.glow, 0.07); PathSvg { path: drawing.shell } }
            Line { strokeWidth: 8; strokeColor: Qt.alpha(stage.glow, 0.2); PathSvg { path: drawing.shell } }
            Line { strokeWidth: 4; strokeColor: Qt.alpha(stage.glow, 0.85); PathSvg { path: drawing.shell } }
        }

        Outline {
            ShapePath {  // shell with the two main buttons
                strokeColor: "#0b0d0e"; strokeWidth: 1.5
                fillGradient: LinearGradient {
                    x1: 540; y1: 80; x2: 690; y2: 556
                    GradientStop { position: 0; color: "#454d53" }
                    GradientStop { position: 0.5; color: "#2c3236" }
                    GradientStop { position: 1; color: "#1b1f22" }
                }
                PathSvg { path: drawing.shell }
            }
            Line { strokeColor: "#0b0d0e"; strokeWidth: 2.5
                   PathSvg { path: "M604 87V94M604 198V288M553 298C570 288 588 285 604 288C634 285 670 290 700 306" } }
            Line { strokeColor: "#1cffffff"; strokeWidth: 1.5
                   PathSvg { path: "M555 301C572 291 588 288 604 291C634 288 669 293 699 309" } }
            // ribs of the right grip
            Line { strokeColor: "#0b0d0e"; strokeWidth: 3
                   PathSvg { path: "M711 300L718 296M711 316L719 312M713 332L721 328M715 348L724 344M717 364L728 360M720 380L732 376M722 396L736 392M724 412L740 408" } }
        }

        component Half: Part {  // left or right main button
            id: half
            property string shape
            property real middle  // of the label, in drawing coordinates
            stage: drawing.owner
            y: 86; height: 200
            dot: Qt.point(middle - x + 18, 40)
            background: Item {
                Outline {
                    x: -half.x; y: -half.y
                    ShapePath {
                        strokeColor: half.selected ? "#ffffff" : "transparent"; strokeWidth: 2
                        joinStyle: ShapePath.RoundJoin
                        fillColor: half.selected ? "#38ffffff" : half.hovered || half.visualFocus
                                                 ? "#1affffff" : "transparent"
                        PathSvg { path: half.shape }
                    }
                }
            }
            contentItem: Item {
                Column {
                    x: half.middle - half.x - width / 2; y: 44
                    width: 58; spacing: 4
                    Icon {
                        anchors.horizontalCenter: parent.horizontalCenter
                        visible: name !== ""
                        name: half.info.icon ?? ""
                        color: "#ffffff"
                    }
                    Text {
                        width: parent.width
                        text: half.summary
                        color: "#dfe3e5"
                        font.pixelSize: 11
                        horizontalAlignment: Text.AlignHCenter
                        wrapMode: Text.Wrap
                        maximumLineCount: 4
                        elide: Text.ElideRight
                    }
                }
            }
        }
        Half {
            name: "left"
            x: 526; width: 76; middle: 555
            shape: "M602 90C580 77 541 79 525 100C512 122 516 165 525 205C531 232 542 256 552 276L558 291C574 285 589 284 602 285Z"
        }
        Half {
            name: "right"
            x: 606; width: 98; middle: 662
            shape: "M606 90C628 77 659 79 679 98C700 120 704 170 703 215C702 245 700 272 700 301C670 288 634 284 606 285Z"
        }

        Part {
            name: "front"
            stage: drawing.owner
            x: 480; y: 114; width: 19; height: 66
            background: Rectangle {
                radius: 8
                gradient: Gradient {
                    GradientStop { position: 0; color: "#434b51" }
                    GradientStop { position: 1; color: "#282d31" }
                }
                border.color: "#0b0d0e"
                Rectangle { anchors { fill: parent; margins: 1 } radius: 7; color: parent.parent.face }
            }
        }

        Rectangle {
            x: 585; y: 94; width: 38; height: 104; radius: 19
            color: "#0b0d0e"
            Rectangle {
                anchors { fill: parent; margins: 2 }
                radius: 17; color: "transparent"
                border { width: 2; color: stage.glow }
                opacity: stage.strength
            }
            Rectangle {
                anchors { fill: parent; margins: 7 }
                radius: 12
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: "#1f2427" }
                    GradientStop { position: 0.5; color: "#4b545a" }
                    GradientStop { position: 1; color: "#1f2427" }
                }
                Repeater {
                    model: 3
                    Rectangle {
                        required property int index
                        x: 1; y: 36 + index * 8; width: 22; height: 2
                        color: "#0b0d0e"; opacity: 0.7
                    }
                }
            }
        }
        Repeater {  // turning the wheel up, pressing it, turning it down
            model: ["wheel-up", "wheel", "wheel-down"]
            Part {
                id: zone
                required property string modelData
                required property int index
                name: modelData
                stage: drawing.owner
                x: 592; y: [101, 131, 161][index]; width: 24; height: 30
                dot: Qt.point(26, 11)
                background: Rectangle {
                    color: zone.face
                    radius: 6
                    topLeftRadius: zone.index === 0 ? 12 : 6
                    topRightRadius: topLeftRadius
                    bottomLeftRadius: zone.index === 2 ? 12 : 6
                    bottomRightRadius: bottomLeftRadius
                }
                contentItem: Item {
                    Icon {
                        anchors.centerIn: parent
                        name: ["chevron-up", "", "chevron-down"][zone.index]
                        size: 20; weight: 2.4
                        color: zone.mark
                    }
                    Rectangle {
                        anchors.centerIn: parent
                        visible: zone.index === 1 && zone.selected
                        width: 8; height: 8; radius: 4
                        color: zone.mark
                    }
                }
            }
        }

        Repeater {
            model: [{name: "dpi-up", sign: "+", y: 209}, {name: "dpi-down", sign: "−", y: 245}]
            Part {
                id: dpi
                required property var modelData
                name: modelData.name
                stage: drawing.owner
                x: 589; y: modelData.y; width: 30; height: 31
                background: Rectangle {
                    radius: 8
                    color: "#1a1e20"; border.color: "#0b0d0e"
                    Rectangle { anchors { fill: parent; margins: 1 } radius: 7; color: dpi.face }
                }
                contentItem: Text {
                    text: dpi.modelData.sign
                    color: dpi.mark
                    font { pixelSize: 17; weight: Font.Bold }
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
            }
        }

        Part {
            id: profile
            name: "profile"
            stage: drawing.owner
            visible: index >= 0
            x: 613; y: 478; width: 50; height: 32
            background: Rectangle {
                radius: 16
                color: "#1a1e20"; border.color: "#0b0d0e"
                Rectangle { anchors { fill: parent; margins: 1 } radius: 15; color: profile.face }
            }
            contentItem: Item {
                Icon {
                    anchors.centerIn: parent
                    name: "profile-next"; size: 19
                    color: profile.mark
                }
            }
        }

        // the side buttons where they are on the mouse; shows which one is selected
        Repeater {
            model: 12
            Outline {
                id: small
                required property int index
                readonly property bool on: index === stage.selected
                readonly property string outline: drawing.smallKey(index)
                readonly property var upper: drawing.thumb[Math.floor(index / 3)]
                readonly property var lower: drawing.thumb[Math.floor(index / 3) + 1]
                readonly property real middle: {  // of this button, across
                    const share = [0.145, 0.455, 0.81][index % 3]
                    return (upper[0] + lower[0] + (upper[2] + lower[2] - upper[0] - lower[0]) * share) / 2
                }

                Line {  // light around the key, or a white ring if it is selected
                    strokeWidth: 10
                    strokeColor: small.on ? "#59ffffff" : Qt.alpha(stage.glow, 0.3 * stage.strength)
                    PathSvg { path: small.outline }
                }
                Line {
                    strokeWidth: 7
                    strokeColor: small.on ? "#ffffff"
                                          : Qt.tint("#0b0d0e", Qt.alpha(stage.glow, 0.85 * stage.strength))
                    PathSvg { path: small.outline }
                }
                Line {
                    readonly property color tone: small.on ? "#ffffff" : "#2b3135"
                    strokeWidth: 4; strokeColor: tone; fillColor: tone
                    PathSvg { path: small.outline }
                }
                Text {
                    x: small.middle - width / 2
                    y: (small.upper[1] + small.lower[1] - height) / 2
                    text: small.index + 1
                    color: small.on ? "#171a1c"
                         : Qt.tint("#98a1a7", Qt.alpha(Qt.tint(stage.glow, "#40ffffff"), stage.strength))
                    font { pixelSize: small.on && small.index % 3 ? 17 : 13; weight: Font.Bold }
                }
                MouseArea {
                    objectName: "small" + (small.index + 1)
                    width: (small.upper[2] - small.upper[0]) * [0.29, 0.33, 0.38][small.index % 3]
                    height: small.lower[1] - small.upper[1]
                    x: small.middle - width / 2
                    y: small.upper[1]
                    enabled: stage.usable
                    cursorShape: Qt.PointingHandCursor
                    onClicked: stage.keyChosen(small.index)
                }
            }
        }

        Repeater {
            model: 12
            Key {
                required property int index
                x: 30 + (index % 3) * 131
                y: 117 + Math.floor(index / 3) * 108
                width: 121; height: 98
                enabled: stage.usable
                info: stage.buttons[index] ?? ({part: String(index + 1)})
                selected: index === stage.selected
                glow: stage.glow
                light: stage.strength
                objectName: "key" + (index + 1)
                onClicked: stage.keyChosen(index)
            }
        }
    }
}
