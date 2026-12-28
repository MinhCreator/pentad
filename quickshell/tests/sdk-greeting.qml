import QtQuick
import QtQml
import qs.theme
import qs.components
import qs.plugins
import "../logic/i18n.mjs" as I18n
Rectangle {
    id: scene
    width: 374; height: 300; color: Theme.tokens.surface
    property string manifestJson: '{}'
    property string widgetBase: ''
    property bool previewMode: false
    property alias host: actualHost
    QtObject {
        id: registry
        property int revision: 0
        property var controllers: ({})
        property var manifest: JSON.parse(scene.manifestJson)
        function entryFor(id,slot){return manifest.id===id&&manifest.allowedSlots.includes(slot)?{manifest,builtin:false,baseUrl:scene.widgetBase}:null;}
    }
    QtObject {
        id: fakeServices
        property bool preview: scene.previewMode
        property bool safeMode: false
        property string apiVersion: '1'
        function text(source,args){return I18n.format(source,args);}
        function plural(count,one,other,args){return I18n.format(count===1?one:other,Object.assign({count},args||{}));}
    }
    Column {
        x:16; y:16; width:parent.width-32; spacing:12
        PentadText {width:parent.width;role:'title';text:'SDK greeting'}
        Item {
            width: parent.width; height: actualHost.implicitHeight+24
            ContinuousSurface { anchors.fill: parent; fill:Theme.tokens.surfaceRaised;extent:Metrics.radiusCard }
            PluginHost {
                id:actualHost;objectName:'sdk-widget-host'
                x:12;y:12;width:parent.width-24;height:implicitHeight
                instanceId:'sdk-example-1';moduleId:registry.manifest.id||''
                context:({slot:'sidebar-right',placementZone:'right-menu',placementSize:'row',presented:true,preview:scene.previewMode})
                settings:({name:'Pentad developer',showCount:true})
                registry:registry;services:fakeServices
            }
        }
        PentadText {width:parent.width;role:'caption';text:'Trusted SDK scaffold · actual external PluginHost'}
    }
}
