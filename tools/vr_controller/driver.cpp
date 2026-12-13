#include <openvr_driver.h>

#include <arpa/inet.h>
#include <cstdio>
#include <cstring>
#include <netinet/in.h>
#include <sys/socket.h>
#include <unistd.h>

using namespace vr;

namespace {

const int kPort = 47811;

enum Button { Menu, Grip, Trigger, Buttons };
const char *const kButtonNames[Buttons] = {"menu", "grip", "trigger"};
const char *const kButtonPaths[Buttons] = {"/input/application_menu/click", "/input/grip/click",
                                           "/input/trigger/click"};

class Controller : public ITrackedDeviceServerDriver {
  public:
    Controller(ETrackedControllerRole role, double x) : role_(role), x_(x) {}

    EVRInitError Activate(uint32_t id) override {
        id_ = id;
        PropertyContainerHandle_t c = VRProperties()->TrackedDeviceToPropertyContainer(id);
        VRProperties()->SetInt32Property(c, Prop_ControllerRoleHint_Int32, role_);
        VRProperties()->SetStringProperty(c, Prop_ControllerType_String, "vive_controller");
        VRProperties()->SetStringProperty(c, Prop_InputProfilePath_String, "{htc}/input/vive_controller_profile.json");
        VRProperties()->SetStringProperty(c, Prop_ModelNumber_String, "Vive. Controller MV");
        VRProperties()->SetStringProperty(c, Prop_ManufacturerName_String, "HTC");
        VRProperties()->SetStringProperty(c, Prop_RenderModelName_String, "vr_controller_vive_1_5");
        VRProperties()->SetStringProperty(c, Prop_TrackingSystemName_String, "thuum_controller");
        VRProperties()->SetInt32Property(c, Prop_DeviceClass_Int32, TrackedDeviceClass_Controller);
        VRProperties()->SetInt32Property(c, Prop_Axis1Type_Int32, k_eControllerAxis_Trigger);
        for (int b = 0; b < Buttons; b++) VRDriverInput()->CreateBooleanComponent(c, kButtonPaths[b], &buttons_[b]);
        VRDriverInput()->CreateScalarComponent(c, "/input/trigger/value", &trigger_, VRScalarType_Absolute,
                                               VRScalarUnits_NormalizedOneSided);
        return VRInitError_None;
    }
    void Deactivate() override { id_ = k_unTrackedDeviceIndexInvalid; }
    void EnterStandby() override {}
    void *GetComponent(const char *) override { return nullptr; }
    void DebugRequest(const char *, char *response, uint32_t size) override {
        if (size) response[0] = 0;
    }
    DriverPose_t GetPose() override {
        DriverPose_t p = {};
        p.qWorldFromDriverRotation.w = p.qDriverFromHeadRotation.w = p.qRotation.w = 1;
        p.vecPosition[0] = x_;
        p.vecPosition[1] = 1.1;
        p.vecPosition[2] = -0.35;
        p.poseIsValid = true;
        p.deviceIsConnected = true;
        p.result = TrackingResult_Running_OK;
        return p;
    }

    void Frame() {
        if (id_ != k_unTrackedDeviceIndexInvalid)
            VRServerDriverHost()->TrackedDevicePoseUpdated(id_, GetPose(), sizeof(DriverPose_t));
    }
    bool Set(const char *name, bool down) {
        for (int b = 0; b < Buttons; b++) {
            if (strcmp(name, kButtonNames[b])) continue;
            bool ok = VRDriverInput()->UpdateBooleanComponent(buttons_[b], down, 0) == VRInputError_None;
            if (b == Trigger) ok = VRDriverInput()->UpdateScalarComponent(trigger_, down, 0) == VRInputError_None && ok;
            return ok;
        }
        return false;
    }

  private:
    ETrackedControllerRole role_;
    double x_;
    uint32_t id_ = k_unTrackedDeviceIndexInvalid;
    VRInputComponentHandle_t buttons_[Buttons] = {};
    VRInputComponentHandle_t trigger_ = 0;
};

class Provider : public IServerTrackedDeviceProvider {
  public:
    EVRInitError Init(IVRDriverContext *context) override {
        VR_INIT_SERVER_DRIVER_CONTEXT(context);
        socket_ = socket(AF_INET, SOCK_DGRAM | SOCK_NONBLOCK, 0);
        sockaddr_in a = {};
        a.sin_family = AF_INET;
        a.sin_port = htons(kPort);
        a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
        if (socket_ < 0 || bind(socket_, reinterpret_cast<sockaddr *>(&a), sizeof a)) {
            VRDriverLog()->Log("thuum_controller: cannot bind its control port");
            if (socket_ >= 0) close(socket_);
            socket_ = -1;
            return VRInitError_Driver_Failed;
        }
        VRServerDriverHost()->TrackedDeviceAdded("thuum_controller_left", TrackedDeviceClass_Controller, &left_);
        VRServerDriverHost()->TrackedDeviceAdded("thuum_controller_right", TrackedDeviceClass_Controller, &right_);
        VRDriverLog()->Log("thuum_controller: listening");
        return VRInitError_None;
    }
    void Cleanup() override {
        if (socket_ >= 0) close(socket_);
        socket_ = -1;
        VR_CLEANUP_SERVER_DRIVER_CONTEXT();
    }
    const char *const *GetInterfaceVersions() override { return k_InterfaceVersions; }
    void RunFrame() override {
        char line[128];
        ssize_t n;
        while ((n = recv(socket_, line, sizeof line - 1, 0)) > 0) {
            line[n] = 0;
            char *hand = strtok(line, " \n");
            char *name = hand ? strtok(nullptr, " \n") : nullptr;
            char *value = name ? strtok(nullptr, " \n") : nullptr;
            bool ok = value && (!strcmp(hand, "L") || !strcmp(hand, "R")) &&
                      (*hand == 'L' ? left_ : right_).Set(name, !strcmp(value, "1"));
            char log[192];
            snprintf(log, sizeof log, "thuum_controller: %s %s %s %s", ok ? "applied" : "refused", hand ? hand : "",
                     name ? name : "", value ? value : "");
            VRDriverLog()->Log(log);
        }
        left_.Frame();
        right_.Frame();
        VREvent_t e;
        while (VRServerDriverHost()->PollNextEvent(&e, sizeof e)) {
        }
    }
    bool ShouldBlockStandbyMode() override { return false; }
    void EnterStandby() override {}
    void LeaveStandby() override {}

  private:
    int socket_ = -1;
    Controller left_{TrackedControllerRole_LeftHand, -0.2};
    Controller right_{TrackedControllerRole_RightHand, 0.2};
};

Provider provider;

}

extern "C" __attribute__((visibility("default"))) void *HmdDriverFactory(const char *name, int *code) {
    if (!strcmp(name, IServerTrackedDeviceProvider_Version)) return &provider;
    if (code) *code = VRInitError_Init_InterfaceNotFound;
    return nullptr;
}
