import QtQuick 2.0;
import calamares.slideshow 1.0;

Presentation {
    id: presentation

    Slide {
        Rectangle { anchors.fill: parent; color: "#0a1438" }
        Text {
            anchors.centerIn: parent
            text: "Installing AT Gaming\nThis takes a few minutes."
            horizontalAlignment: Text.AlignHCenter
            color: "#eaf2ff"
            font.pixelSize: 28
        }
    }
}
