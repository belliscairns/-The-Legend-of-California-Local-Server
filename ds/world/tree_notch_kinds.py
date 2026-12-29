"""The trees that can show a notch (tree_notch.py): name:pieces of trunk:limbs:the trunk's width[:limbs without a twig of their own].
READ 26 December 2026 from the game's own file of each (ACM_<name>, class AltaCompositeMesh; emulator_out/swarm16/data/acm.pickle), all 216:
the trunk's root is <name>_timber_piece0, limb N is <name>_childN on the socket "childN", its twig <name>_childN_child0 on "child0", the stump
<name>_stump, the pieces are counted there, and the tree it is made for is the plain mesh <name>, never the FoliageMesh_ one.
The ORDER is for good (the announced numbers follow it): new ones go to the end."""
KINDS = {name: (int(pieces), int(limbs), frozenset(map(int, filter(None, (bare or [""])[0].split(",")))), float(width))
         for name, pieces, limbs, width, *bare in (row.split(":") for row in """
    alpine_fir_lrg_01:2:12:14.7 black_oak_lrg_01:7:13:64.5 black_oak_med_01:4:13:62.1 black_oak_sap_01:1:5:17.4
    black_oak_sml_01:2:8:48.7 blue_oak_lrg_01:5:13:153.8 blue_oak_lrg_02:6:11:191.6 blue_oak_med_01:4:13:95.1
    blue_oak_med_02:2:6:213.7 blue_oak_sapling_01:2:11:16.7 blue_oak_sml_01:3:13:49.2 cali_fan_palm_lrg_01:6:0:40.9
    cali_fan_palm_lrg_02:7:0:44.1 cali_fan_palm_lrg_03:8:0:31.1 cali_fan_palm_lrg_04:7:0:36.4 cali_fan_palm_lrg_tall_01:8:0:29.1
    cali_fan_palm_lrg_tall_02:9:0:29.2 cali_fan_palm_med_01:4:0:29.3 cali_fan_palm_med_02:4:0:25.1
    cali_fan_palm_med_tall_01:5:0:21.2 cali_fan_palm_sml_01:1:0:18.9 cali_fan_palm_sml_02:1:0:20.3 cali_fan_palm_sml_04:2:0:19.3
    coastal_redwood_lrg_01:34:14:705.2 coastal_redwood_lrg_02:32:15:545.9 coastal_redwood_lrg_03:40:15:596.8
    coastal_redwood_lrg_04:40:15:420.2 coastal_redwood_med_01:23:14:275.9:9,10,11,12,13
    coastal_redwood_med_02:18:15:206.5:0,1,2,3,4,5,6,7,8 coastal_redwood_med_03:18:15:187.0:7,8,9,10,11,12,13,14
    coastal_redwood_sap_01:8:15:74.1:5,6,7,8,9,10,11,12,13,14 coastal_redwood_sap_02:7:13:66.9
    coastal_redwood_sap_03:2:13:20.2:0,1,2,3,4,5,6,7,8,9,10,11,12 coastal_redwood_sml_01:14:15:135.5:6,7,8,9,10,11,12,13,14
    coastal_redwood_sml_02:11:11:112.1:5,6,7,8,9,10 cottonwood_lrg_01:7:14:59.3 cottonwood_lrg_02:7:15:116.1
    cottonwood_lrg_dead_01:7:12:60.6:9,10 cottonwood_lrg_dead_02:5:11:57.9:9,10 cottonwood_lrg_dead_03:7:11:59.8:10
    cottonwood_med_01:4:9:57.5 cottonwood_med_02:4:13:57.6:7,8,9,10,11,12 cottonwood_med_dead_01:3:12:35.2:7
    cottonwood_med_dead_02:3:7:36.2:0,5 cottonwood_sml_01:2:6:19.8 cottonwood_sml_02:2:10:15.9 cottonwood_sml_03:3:12:17.8
    cottonwood_sml_dead_01:1:9:19.3 cottonwood_sml_dead_03:1:8:20.1 douglas_fir_lrg_01:20:15:131.0 douglas_fir_lrg_02:24:15:134.8
    douglas_fir_lrg_03:20:15:163.8 douglas_fir_med_01:12:15:54.9 douglas_fir_med_02:16:15:61.8 douglas_fir_med_03:13:15:93.5
    douglas_fir_sml_01:8:15:30.0 douglas_fir_sml_02:5:15:28.2 eucalyptus_tree_large_01:11:11:73.5
    eucalyptus_tree_large_02:7:8:71.3 eucalyptus_tree_large_03:8:11:79.8 eucalyptus_tree_large_05:11:12:112.7
    eucalyptus_tree_med_01:5:12:55.5 eucalyptus_tree_med_02:5:8:59.4 eucalyptus_tree_med_03:5:8:58.8
    eucalyptus_tree_med_dead_01:5:9:59.0 eucalyptus_tree_sml_01:3:5:26.9 eucalyptus_tree_sml_02:3:4:29.0
    foothill_pine_lrg_01:4:10:61.4 foothill_pine_lrg_02:4:11:60.4 foothill_pine_lrg_03:5:5:63.1 foothill_pine_med_01:3:8:25.4
    foothill_pine_med_02:2:5:23.7 incense_cedar_lrg_01:12:15:104.8 incense_cedar_lrg_02:12:15:103.1
    incense_cedar_lrg_03:15:15:106.3 incense_cedar_lrg_04:13:15:130.0 incense_cedar_lrg_05:12:13:132.2
    incense_cedar_med_01:9:15:54.8 incense_cedar_med_02:8:15:53.6 incense_cedar_sml_01:5:12:21.3 joshua_tree_lrg_01:2:3:51.0
    joshua_tree_lrg_02:2:2:51.3 joshua_tree_lrg_03:1:1:55.8 joshua_tree_lrg_04:1:2:45.7 joshua_tree_med_01:1:1:10.0
    joshua_tree_med_02:1:3:10.0 joshua_tree_med_03:1:1:10.0 joshua_tree_med_04:1:2:10.0 leyland_cypress_lrg_01:9:15:33.7
    leyland_cypress_med_01:4:15:24.1 live_oak_lrg_01:3:13:188.5 live_oak_lrg_02:5:13:189.8 live_oak_lrg_03:6:10:203.2
    live_oak_lrg_dead_01:6:14:176.5:0,1,2,3,4,5,6 live_oak_lrg_dead_02:6:10:243.2:4,5,6,7,8,9
    live_oak_med_01:2:14:97.8:5,6,7,8,9,10,11,12,13 live_oak_med_02:2:14:100.1:5,6,7,8,9,10,11,12,13
    live_oak_sml_01:1:14:53.8:4,5,6,7,8,9,10,11,12,13 live_oak_sml_02:1:12:53.9:4,5,6,7,8,9,10,11 live_oak_sml_dead_01:1:5:53.2
    live_oak_sml_dead_02:1:6:80.7 manzanita_tree_dead_lrg_01:1:8:29.9 manzanita_tree_dead_lrg_02:1:11:37.1:0,2,4
    manzanita_tree_lrg_01:1:9:29.3 manzanita_tree_lrg_02:1:7:37.8 manzanita_tree_med_01:1:2:26.4
    monterey_cypress_lrg_01:5:13:101.3:5 monterey_cypress_lrg_02:8:10:143.1 monterey_cypress_lrg_03:7:12:107.8
    monterey_cypress_lrg_04:4:12:98.0 monterey_cypress_med_01:3:12:48.4 monterey_cypress_med_02:3:7:48.7
    monterey_pine_lrg_01:10:12:102.0 monterey_pine_lrg_02:8:11:103.4 monterey_pine_lrg_03:9:13:107.3
    monterey_pine_lrg_04:11:14:69.1 monterey_pine_med_01:5:11:34.9:3,4,5,6,7,8,9,10
    monterey_pine_med_02:4:11:35.6:3,4,5,6,7,8,9,10 mountain_hemlock_lrg_01:7:15:56.4
    mountain_hemlock_lrg_02:8:15:51.8:0,1,2,3,4,5,6,7,8,9 mountain_hemlock_lrg_03:7:15:70.0:0,1
    mountain_hemlock_lrg_04:4:14:54.6:0,1,2,3 mountain_hemlock_med_01:5:15:44.9 mountain_hemlock_med_02:5:15:65.1
    mountain_hemlock_med_03:3:15:60.1 mountain_hemlock_sml_01:2:15:26.2 mountain_hemlock_sml_02:2:0:22.6
    palo_verde_lrg_01:1:3:42.0 palo_verde_lrg_02:1:11:25.7 palo_verde_lrg_03:2:7:62.4 palo_verde_lrg_04:2:13:38.7
    palo_verde_med_01:1:10:27.9 pinyon_pine_lrg_01:6:15:72.6:6,7,8,9,10,11,12,13,14
    pinyon_pine_lrg_02:5:15:43.3:5,6,7,8,9,10,11,12 pinyon_pine_lrg_03:5:14:41.8:6,7,8,9,10,11,12,13
    pinyon_pine_lrg_dead_01:7:15:78.3:2,4,6,8,10,11,12,13,14 pinyon_pine_lrg_dead_02:4:15:71.1:0,4,11,12,13,14
    pinyon_pine_lrg_dead_03:4:15:74.0:6,8,9,10,11,12,13,14 pinyon_pine_lrg_dead_04:6:15:74.4:4,5,7,13,14
    pinyon_pine_med_01:4:12:42.1:5,6,7,8,9,10,11 pinyon_pine_med_02:3:15:39.1:8,9,10,11,12,13,14
    pinyon_pine_med_03:4:14:37.8:1,2,3,4,5,6,7 pinyon_pine_med_dead_01:3:15:32.4:1,3,13,14
    pinyon_pine_sml_01:1:10:17.2:4,5,6,7,8,9 pinyon_pine_sml_02:1:15:17.6:0,5,6,10
    pinyon_pine_sml_03:2:15:15.8:6,7,8,9,10,11,12,13,14 pinyon_pine_sml_04:1:12:16.8:5,6,7,8,9,10,11
    pinyon_pine_sml_05:2:15:15.8:3,7,8,11,12,13,14 pinyon_pine_sml_dead_01:2:13:18.1:0,6
    pinyon_pine_sml_dead_02:2:14:17.3:1,3,8,11,12,13 quaking_aspen_lrg_01:8:12:47.8 quaking_aspen_lrg_02:9:15:47.3
    quaking_aspen_lrg_03:10:13:50.4 quaking_aspen_med_01:6:12:38.9 quaking_aspen_med_02:5:12:39.1 quaking_aspen_med_03:6:13:42.1
    quaking_aspen_sml_01:2:8:16.9 quaking_aspen_sml_02:3:13:18.7 quaking_aspen_sml_03:2:4:17.8 redshank_lrg_01:1:5:18.2
    redshank_lrg_02:1:6:17.9 rhododendron_lrg_01:3:11:14.9 rhododendron_lrg_01_flowers:3:9:14.8 rhododendron_lrg_02:4:7:16.5
    sequoia_lrg_01:20:12:437.0 sequoia_lrg_02:21:14:519.1 sequoia_med_01:15:13:319.6 sequoia_med_02:13:14:304.8
    sequoia_sml_01:8:12:220.1 weeping_willow_lrg_01:5:7:154.4 weeping_willow_lrg_02:6:9:191.6 weeping_willow_med_01:3:4:52.1
    weeping_willow_sml_01:1:3:26.9 western_juniper_fresh_sml_01:3:15:39.7 western_juniper_fresh_sml_02:2:15:36.1
    western_juniper_fresh_sml_03:2:14:31.7 western_juniper_lrg_01:2:6:114.4 western_juniper_lrg_02:1:6:114.0
    western_juniper_lrg_03:2:6:175.9 western_juniper_lrg_dead_01:2:6:97.1 western_juniper_lrg_dead_02:2:7:101.4
    western_juniper_lrg_dead_03:2:8:100.6 western_juniper_lrg_dead_04:3:8:107.1 western_juniper_lrg_dead_05:2:7:77.0
    western_juniper_lrg_trunk_01:2:7:96.8 western_juniper_lrg_trunk_02:2:8:98.3 western_juniper_lrg_trunk_03:3:6:144.9
    western_juniper_lrg_trunk_04:3:6:135.7 western_juniper_med_01:1:7:41.0 western_juniper_med_02:1:8:35.4
    whitebark_pine_lrg_01:6:13:80.5:0,1,2,3,4,5,6,7,8,9,10,11,12 whitebark_pine_lrg_02:5:13:79.6:0,1,2,3,4,5,6,7,8,9,10,11,12
    whitebark_pine_lrg_03:6:15:78.7:0,1,2,3,4,5,6,7,8,9,10,11,12,13,14
    whitebark_pine_lrg_04:4:14:73.3:0,1,2,3,4,5,6,7,8,9,10,11,12,13
    whitebark_pine_lrg_05:4:15:74.3:0,1,2,3,4,5,6,7,8,9,10,11,12,13,14
    whitebark_pine_lrg_dead_01:6:14:79.1:0,1,2,3,4,5,6,7,8,9,10,11,12,13 whitebark_pine_lrg_dead_02:6:12:95.4
    whitebark_pine_med_01:3:14:68.2:0,1,2,3,4,5,6,7,8,9,10,11,12,13
    whitebark_pine_med_02:3:14:62.0:0,1,2,3,4,5,6,7,8,9,10,11,12,13
    whitebark_pine_med_03:3:15:68.0:2,3,4,5,6,7,8,9,10,11,12,13,14 whitebark_pine_med_04:2:10:59.6:0,1,2,3,4,5,6,7,8,9
    whitebark_pine_med_dead_01:2:9:51.0:0,1,2,3,4,5,6,7,8 whitebark_pine_sml_dead_01:1:11:48.0:0,1,2,3,4,5,6,7,8,9,10
    whitebark_pine_sml_dead_02:1:13:48.5:0,1,2,3,4,5,6,7,8,9,10,11,12 yellow_pine_dead_01:10:15:55.6
    yellow_pine_dead_02:9:14:53.2 yellow_pine_lrg_01:9:15:64.0 yellow_pine_lrg_02:9:15:63.6 yellow_pine_lrg_03:10:14:83.6
    yellow_pine_lrg_04:7:15:48.6 yellow_pine_lrg_05:11:15:64.6 yellow_pine_med_01:5:15:36.2 yellow_pine_med_02:5:15:36.2
    yellow_pine_med_03:5:15:36.9 yellow_pine_sml_01:2:14:16.3 yellow_pine_sml_02:2:12:16.3
""".split())}
