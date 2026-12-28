import QtQuick
import qs.components

StudioCard {
    required property string instanceId
    required property var context
    required property var settings
    required property var services
    required property var controller
    // Imported or edited JSON is always revalidated by the shared renderer.
    document: settings.designJson
    clockDate: services.clock?.date || new Date(2000, 0, 1, 9, 41)
}
