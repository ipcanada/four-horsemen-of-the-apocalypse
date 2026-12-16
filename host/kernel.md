# Host kernel parameters

Required on the kernel command line, then a reboot:

```
intel_iommu=on iommu=pt
```

`host/check-cmdline.sh` reports whether the running kernel has both.

Optional, if you want 1 GiB hugepages reserved from boot instead of (or as well as) the sysfs knob `host/hugepages.sh` writes:

```
default_hugepagesz=1G hugepagesz=1G
```

Per-node counts still belong in sysfs. A global `hugepages=` number can land pages on the wrong socket.

Optional early bind, once `host/discover.sh` has shown the device IDs. Every 3090 shares an id, so this grabs all of them, which is what a four-guest boot wants:

```
vfio-pci.ids=10de:2204,10de:1aef
```

Confirm the ids from `lspci -nn`. `10de:2204` is the common GA102 3090 id and `10de:1aef` is the common HDMI audio function; other board partners differ. Prefer `host/vfio-bind.sh` with explicit BDFs when you want to bind after boot and after the llama.cpp baseline.

This repo does not set `video=efifb:off`. On a machine with no iGPU that parameter can remove the only console, and it has not been tried here.
