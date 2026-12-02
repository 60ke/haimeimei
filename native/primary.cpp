// Listen for text selections via KDE's ext-data-control-v1. Watch mode never reads bytes.
#include "data-control.h"
#include <wayland-client.h>
#include <unistd.h>
#include <poll.h>
#include <cstring>
#include <cstdio>
#include <string>

struct Offer { std::string mime; bool private_data=false; };
static wl_seat *seat;
static ext_data_control_manager_v1 *manager;
static wl_display *display;
static bool reading, initialized;
static void mime(void *data,ext_data_control_offer_v1 *,const char *type){
    auto &offer=*static_cast<Offer*>(data);
    if (!strcmp(type,"text/plain;charset=utf-8") ||
        (offer.mime.empty() && (!strcmp(type,"text/plain") || !strcmp(type,"UTF8_STRING"))))
        offer.mime=type;
    if (!strcmp(type,"x-kde-passwordManagerHint") || !strcmp(type,"application/x-keepassxc-secret") ||
        !strcmp(type,"org.nspasteboard.ConcealedType")) offer.private_data=true;
}
static const ext_data_control_offer_v1_listener types={mime};
static void offered(void*,ext_data_control_device_v1*,ext_data_control_offer_v1 *offer){
    ext_data_control_offer_v1_add_listener(offer,&types,new Offer);
}
static void dispose(ext_data_control_offer_v1 *offer){
    if (offer){ delete static_cast<Offer*>(ext_data_control_offer_v1_get_user_data(offer));ext_data_control_offer_v1_destroy(offer); }
}
static void clipboard(void*,ext_data_control_device_v1*,ext_data_control_offer_v1 *offer){dispose(offer);}
static void finished(void*,ext_data_control_device_v1*){_exit(1);}
static void primary(void*,ext_data_control_device_v1*,ext_data_control_offer_v1 *offer){
    auto *meta=offer?static_cast<Offer*>(ext_data_control_offer_v1_get_user_data(offer)):nullptr;
    bool usable=meta && !meta->mime.empty() && !meta->private_data;
    if (reading && usable) {
        int fd[2]; if(pipe(fd))_exit(1);
        ext_data_control_offer_v1_receive(offer,meta->mime.c_str(),fd[1]);close(fd[1]);wl_display_flush(display);
        pollfd ready={fd[0],POLLIN,0};std::string text;char buf[8192];
        while(poll(&ready,1,1500)>0){
            ssize_t n=read(fd[0],buf,sizeof(buf));if(n==0){fwrite(text.data(),1,text.size(),stdout);fflush(stdout);_exit(0);}
            if(n<0 || text.size()+n>1024*1024)break;
            text.append(buf,n);
        }
        _exit(1);
    }
    if (initialized && !reading){puts(usable?"show":"hide");fflush(stdout);}
    dispose(offer);
}
static const ext_data_control_device_v1_listener events={offered,clipboard,finished,primary};
static void global(void*,wl_registry *r,uint32_t id,const char *name,uint32_t){
    if(!strcmp(name,"wl_seat")&&!seat)seat=(wl_seat*)wl_registry_bind(r,id,&wl_seat_interface,1);
    if(!strcmp(name,"ext_data_control_manager_v1"))manager=(ext_data_control_manager_v1*)wl_registry_bind(r,id,&ext_data_control_manager_v1_interface,1);
}
static void removed(void*,wl_registry*,uint32_t){}
int main(int argc,char**argv){
    reading=argc==2 && !strcmp(argv[1],"--read"); if(reading)alarm(3);
    display=wl_display_connect(nullptr);if(!display)return 1;
    auto *r=wl_display_get_registry(display);static const wl_registry_listener globals={global,removed};
    wl_registry_add_listener(r,&globals,nullptr);wl_display_roundtrip(display);
    if(!seat || !manager)return 2;
    auto *d=ext_data_control_manager_v1_get_data_device(manager,seat);
    ext_data_control_device_v1_add_listener(d,&events,nullptr);wl_display_roundtrip(display);
    initialized=true;if(reading)return 1;
    while(wl_display_dispatch(display)>=0){} return 1;
}
