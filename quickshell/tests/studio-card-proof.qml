import QtQuick
import QtQml
import qs.theme
import qs.components
import qs.features.settings
import qs.plugins
import qs.services
import "../logic/config.mjs" as Config
import "../logic/studio-card-contract.mjs" as Contract
import "../logic/i18n.mjs" as I18n
Rectangle {
    id: scene
    width:720;height:800;color:Theme.tokens.surface
    property string catalogJson: '{}'
    property string inputJson: JSON.stringify(Contract.starterCard)
    property alias studio: realStudio
    property alias config: fakeConfig
    property alias shellView: host
    property var installedPlacement: fakeConfig.documents.layout.widgets.filter(w=>w.moduleId==='pentad.studio-card').slice(-1)[0] || null
    QtObject {
        id: fakeConfig
        property var documents: ({layout:Config.parseDocument('layout', JSON.stringify(Config.defaults.layout)).value})
        property var revisions: ({layout:'layout-0'})
        property var documentStates: ({layout:{kind:'ready'}})
        property var writing: ({})
        property int serial:0
        signal commandFinished(string id,var result)
        function save(name,value,revision,meta) {
            const id='rev-'+(++serial);
            Qt.callLater(()=>{if(revisions[name]!==revision){commandFinished(id,{ok:false,reason:'conflict'});return;}
                documents=({layout:value});revisions=({layout:id});commandFinished(id,{ok:true,revision:id});});return id;
        }
        function intervene(){revisions=({layout:'external-write'});}
    }
    QtObject {
        id: fakeRegistry
        property var catalog:JSON.parse(scene.catalogJson)
        property int revision:0
        property var controllers: ({})
        function entryFor(id,slot){const item=catalog[id];return item?.manifest.allowedSlots.includes(slot)?{manifest:item.manifest,builtin:true,baseUrl:Qt.resolvedUrl('../widgets/studio-card/').toString()}:null;}
    }
    QtObject {
        id: fakeServices
        property bool preview:false
        property bool safeMode:false
        property var config:fakeConfig
        property var plugins:fakeRegistry
        property var studioCards:realStudio
        property var clock:({date:new Date(2026,11,28,9,41)})
        function text(source,args){return I18n.format(source,args);}
    }
    StudioCards { id:realStudio;services:fakeServices }
    function review() {
        const p=realStudio.previewFile(scene.inputJson);if(!p.ok)return false;
        realStudio.chosen=p.summary.file;realStudio.chosenRevision=fakeConfig.revisions.layout;return true;
    }
    Flickable {
        anchors.fill:parent;anchors.margins:16;contentHeight:body.implicitHeight;clip:true
        Column {
            id:body;width:parent.width;spacing:16
            SettingsStudioCards {width:parent.width;services:fakeServices}
            PentadText {width:parent.width;text:'Right-menu widget (actual PluginHost)';role:'caption';visible:!!scene.installedPlacement}
            PluginHost {
                id:host
                objectName:"studio-host"
                visible:!!scene.installedPlacement
                width:Math.min(parent.width,366);height:visible?implicitHeight:0
                instanceId:scene.installedPlacement?.instanceId||''
                moduleId:'pentad.studio-card'
                context:({slot:'sidebar-right',placementZone:'right-menu',placementSize:'row',presented:true})
                settings:scene.installedPlacement?.settings||{}
                registry:fakeRegistry;services:fakeServices
            }
        }
    }
}
