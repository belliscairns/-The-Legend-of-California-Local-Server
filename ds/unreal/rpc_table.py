"""AltaPlayerController net-field table: every replicated property and every
RPC, numbered the way the engine numbers them on the wire (the RepIndex of an
RPC content block).

READ FROM THE EXECUTABLE 2026-12-21 (then named AltaClient-LocalBrowser-Win64-Test.exe, now AltaClient-Win64-Test.exe,
reflection tables; generator: emulator_out/ghidra/targeted/cc5/gen_rpc_table.py).
No game run was needed to build it.

Numbering (stock UE 5.6 FClassNetCache, INFERRED from the engine and CONFIRMED by
the six captured indices in tests/test_rpc_table.py):
  * classes from the root down: Actor, Controller, PlayerController,
    AltaGamePlayerController (UObject has no net fields);
  * within one class, first its replicated properties, then its net functions
    sorted by name without regard to case ("Server_..." before "ServerB...");
  * a function that overrides a parent's net function is not a new field.
The counts are READ: Actor 10 properties / 0 calls, Controller 2 / 2,
PlayerController 2 / 77, AltaGamePlayerController 0 / 53, so the native
classes own indices 0..145. The order of properties inside one class is
INFERRED (reflection-table order); the function indices do not depend on it.

The Blueprint class the server spawns (AltaPlayerController_C) lives in the pak,
not the executable. Any net fields it adds come after 145 and are UNKNOWN.

Each entry: (class, kind, name, type-or-direction, reliable, has_validate, params)
  kind "property": type is the property type; reliable/has_validate are None.
  kind "function": direction is "server" (client -> server) or "client"
  (server -> client); params are (name, type, "in"/"out").
"""

FIELDS = (
    ('Actor', 'property', 'bReplicateMovement', 'Bool', None, None, ()),  # 0
    ('Actor', 'property', 'bHidden', 'Bool', None, None, ()),  # 1
    ('Actor', 'property', 'bTearOff', 'Bool', None, None, ()),  # 2
    ('Actor', 'property', 'bCanBeDamaged', 'Bool', None, None, ()),  # 3
    ('Actor', 'property', 'RemoteRole', 'Byte', None, None, ()),  # 4
    ('Actor', 'property', 'AttachmentReplication', 'FRepAttachment', None, None, ()),  # 5
    ('Actor', 'property', 'ReplicatedMovement', 'FRepMovement', None, None, ()),  # 6
    ('Actor', 'property', 'Owner', 'Object', None, None, ()),  # 7
    ('Actor', 'property', 'Role', 'Byte', None, None, ()),  # 8
    ('Actor', 'property', 'Instigator', 'Object', None, None, ()),  # 9
    ('Controller', 'property', 'PlayerState', 'Object', None, None, ()),  # 10
    ('Controller', 'property', 'Pawn', 'Object', None, None, ()),  # 11
    ('Controller', 'function', 'ClientSetLocation', 'client', True, True, (('NewLocation', 'FVector', 'in'), ('NewRotation', 'FRotator', 'in'))),  # 12
    ('Controller', 'function', 'ClientSetRotation', 'client', True, True, (('NewRotation', 'FRotator', 'in'), ('bResetCamera', 'Bool', 'in'))),  # 13
    ('PlayerController', 'property', 'TargetViewRotation', 'FRotator', None, None, ()),  # 14
    ('PlayerController', 'property', 'SpawnLocation', 'FVector', None, None, ()),  # 15
    ('PlayerController', 'function', 'ClientAckTimeDilation', 'client', False, False, (('TimeDilation', 'Float', 'in'), ('ServerStep', 'Int', 'in'))),  # 16
    ('PlayerController', 'function', 'ClientAckUpdateLevelVisibility', 'client', True, False, (('PackageName', 'Name', 'in'), ('TransactionId', 'FNetLevelVisibilityTransactionId', 'in'), ('bClientAckCanMakeVisible', 'Bool', 'in'))),  # 17
    ('PlayerController', 'function', 'ClientAddTextureStreamingLoc', 'client', True, False, (('InLoc', 'FVector', 'in'), ('Duration', 'Float', 'in'), ('bOverrideLocation', 'Bool', 'in'))),  # 18
    ('PlayerController', 'function', 'ClientCancelPendingMapChange', 'client', True, False, ()),  # 19
    ('PlayerController', 'function', 'ClientCapBandwidth', 'client', True, False, (('Cap', 'Int', 'in'),)),  # 20
    ('PlayerController', 'function', 'ClientClearCameraLensEffects', 'client', True, False, ()),  # 21
    ('PlayerController', 'function', 'ClientCommitMapChange', 'client', True, False, ()),  # 22
    ('PlayerController', 'function', 'ClientEnableNetworkVoice', 'client', True, False, (('bEnable', 'Bool', 'in'),)),  # 23
    ('PlayerController', 'function', 'ClientEndOnlineSession', 'client', True, False, ()),  # 24
    ('PlayerController', 'function', 'ClientFlushLevelStreaming', 'client', True, False, ()),  # 25
    ('PlayerController', 'function', 'ClientForceGarbageCollection', 'client', True, False, ()),  # 26
    ('PlayerController', 'function', 'ClientGameEnded', 'client', True, False, (('EndGameFocus', 'Object', 'in'), ('bIsWinner', 'Bool', 'in'))),  # 27
    ('PlayerController', 'function', 'ClientGotoState', 'client', True, False, (('NewState', 'Name', 'in'),)),  # 28
    ('PlayerController', 'function', 'ClientIgnoreLookInput', 'client', True, False, (('bIgnore', 'Bool', 'in'),)),  # 29
    ('PlayerController', 'function', 'ClientIgnoreMoveInput', 'client', True, False, (('bIgnore', 'Bool', 'in'),)),  # 30
    ('PlayerController', 'function', 'ClientMessage', 'client', True, False, (('S', 'Str', 'in'), ('Type', 'Name', 'in'), ('MsgLifeTime', 'Float', 'in'))),  # 31
    ('PlayerController', 'function', 'ClientMutePlayer', 'client', True, False, (('PlayerId', 'FUniqueNetIdRepl', 'in'),)),  # 32
    ('PlayerController', 'function', 'ClientPlayForceFeedback_Internal', 'client', False, False, (('ForceFeedbackEffect', 'Object', 'in'), ('Params', 'FForceFeedbackParameters', 'in'))),  # 33
    ('PlayerController', 'function', 'ClientPlaySound', 'client', False, False, (('Sound', 'Object', 'in'), ('VolumeMultiplier', 'Float', 'in'), ('PitchMultiplier', 'Float', 'in'))),  # 34
    ('PlayerController', 'function', 'ClientPlaySoundAtLocation', 'client', False, False, (('Sound', 'Object', 'in'), ('Location', 'FVector', 'in'), ('VolumeMultiplier', 'Float', 'in'), ('PitchMultiplier', 'Float', 'in'))),  # 35
    ('PlayerController', 'function', 'ClientPrepareMapChange', 'client', True, False, (('LevelName', 'Name', 'in'), ('bFirst', 'Bool', 'in'), ('bLast', 'Bool', 'in'))),  # 36
    ('PlayerController', 'function', 'ClientPrestreamTextures', 'client', True, False, (('ForcedActor', 'Object', 'in'), ('ForceDuration', 'Float', 'in'), ('bEnableStreaming', 'Bool', 'in'), ('CinematicTextureGroups', 'Int', 'in'))),  # 37
    ('PlayerController', 'function', 'ClientReceiveLocalizedMessage', 'client', True, False, (('Message', 'Class', 'in'), ('Switch', 'Int', 'in'), ('RelatedPlayerState_1', 'Object', 'in'), ('RelatedPlayerState_2', 'Object', 'in'), ('OptionalObject', 'Object', 'in'))),  # 38
    ('PlayerController', 'function', 'ClientRepObjRef', 'client', True, False, (('Object', 'Object', 'in'),)),  # 39
    ('PlayerController', 'function', 'ClientReset', 'client', True, False, ()),  # 40
    ('PlayerController', 'function', 'ClientRestart', 'client', True, False, (('NewPawn', 'Object', 'in'),)),  # 41
    ('PlayerController', 'function', 'ClientRetryClientRestart', 'client', True, False, (('NewPawn', 'Object', 'in'),)),  # 42
    ('PlayerController', 'function', 'ClientReturnToMainMenuWithTextReason', 'client', True, False, (('ReturnReason', 'Text', 'in'),)),  # 43
    ('PlayerController', 'function', 'ClientSetBlockOnAsyncLoading', 'client', True, False, ()),  # 44
    ('PlayerController', 'function', 'ClientSetCameraFade', 'client', True, False, (('bEnableFading', 'Bool', 'in'), ('FadeColor', 'FColor', 'in'), ('FadeAlpha', 'FVector2D', 'in'), ('FadeTime', 'Float', 'in'), ('bFadeAudio', 'Bool', 'in'), ('bHoldWhenFinished', 'Bool', 'in'))),  # 45
    ('PlayerController', 'function', 'ClientSetCameraMode', 'client', True, False, (('NewCamMode', 'Name', 'in'),)),  # 46
    ('PlayerController', 'function', 'ClientSetCinematicMode', 'client', True, False, (('bInCinematicMode', 'Bool', 'in'), ('bAffectsMovement', 'Bool', 'in'), ('bAffectsTurning', 'Bool', 'in'), ('bAffectsHUD', 'Bool', 'in'))),  # 47
    ('PlayerController', 'function', 'ClientSetForceMipLevelsToBeResident', 'client', True, False, (('Material', 'Object', 'in'), ('ForceDuration', 'Float', 'in'), ('CinematicTextureGroups', 'Int', 'in'))),  # 48
    ('PlayerController', 'function', 'ClientSetHUD', 'client', True, False, (('NewHUDClass', 'Class', 'in'),)),  # 49
    ('PlayerController', 'function', 'ClientSetSpectatorWaiting', 'client', True, False, (('bWaiting', 'Bool', 'in'),)),  # 50
    ('PlayerController', 'function', 'ClientSetupNetworkPhysicsTimestamp', 'client', True, False, (('Timestamp', 'FAsyncPhysicsTimestamp', 'in'),)),  # 51
    ('PlayerController', 'function', 'ClientSetViewTarget', 'client', True, False, (('A', 'Object', 'in'), ('TransitionParams', 'FViewTargetTransitionParams', 'in'))),  # 52
    ('PlayerController', 'function', 'ClientSpawnCameraLensEffect', 'client', False, False, (('LensEffectEmitterClass', 'Class', 'in'),)),  # 53
    ('PlayerController', 'function', 'ClientSpawnGenericCameraLensEffect', 'client', False, False, (('LensEffectEmitterClass', 'Class', 'in'),)),  # 54
    ('PlayerController', 'function', 'ClientStartCameraShake', 'client', False, False, (('Shake', 'Class', 'in'), ('Scale', 'Float', 'in'), ('UnderlyingType', 'Byte', 'in'), ('PlaySpace', 'Enum', 'in'), ('UserPlaySpaceRot', 'FRotator', 'in'))),  # 55
    ('PlayerController', 'function', 'ClientStartOnlineSession', 'client', True, False, ()),  # 56
    ('PlayerController', 'function', 'ClientStopCameraShake', 'client', True, False, (('Shake', 'Class', 'in'), ('bImmediately', 'Bool', 'in'))),  # 57
    ('PlayerController', 'function', 'ClientStopForceFeedback', 'client', True, False, (('ForceFeedbackEffect', 'Object', 'in'), ('Tag', 'Name', 'in'))),  # 58
    ('PlayerController', 'function', 'ClientTeamMessage', 'client', True, False, (('SenderPlayerState', 'Object', 'in'), ('S', 'Str', 'in'), ('Type', 'Name', 'in'), ('MsgLifeTime', 'Float', 'in'))),  # 59
    ('PlayerController', 'function', 'ClientTravelInternal', 'client', True, False, (('URL', 'Str', 'in'), ('TravelType', 'Byte', 'in'), ('bSeamless', 'Bool', 'in'), ('MapPackageGuid', 'FGuid', 'in'))),  # 60
    ('PlayerController', 'function', 'ClientUnmutePlayer', 'client', True, False, (('PlayerId', 'FUniqueNetIdRepl', 'in'),)),  # 61
    ('PlayerController', 'function', 'ClientUnmutePlayers', 'client', True, False, (('PlayerIds', 'Array<FUniqueNetIdRepl>', 'in'),)),  # 62
    ('PlayerController', 'function', 'ClientUpdateLevelStreamingStatus', 'client', True, False, (('PackageName', 'Name', 'in'), ('bNewShouldBeLoaded', 'Bool', 'in'), ('bNewShouldBeVisible', 'Bool', 'in'), ('bNewShouldBlockOnLoad', 'Bool', 'in'), ('LODIndex', 'Int', 'in'), ('TransactionId', 'FNetLevelVisibilityTransactionId', 'in'), ('bNewShouldBlockOnUnload', 'Bool', 'in'))),  # 63
    ('PlayerController', 'function', 'ClientUpdateMultipleLevelsStreamingStatus', 'client', True, False, (('LevelStatuses', 'Array<FUpdateLevelStreamingLevelStatus>', 'in'),)),  # 64
    ('PlayerController', 'function', 'ClientVoiceHandshakeComplete', 'client', True, False, ()),  # 65
    ('PlayerController', 'function', 'ClientWasKicked', 'client', True, False, (('KickReason', 'Text', 'in'),)),  # 66
    ('PlayerController', 'function', 'OnServerStartedVisualLogger', 'client', True, False, (('bIsLogging', 'Bool', 'in'),)),  # 67
    ('PlayerController', 'function', 'ServerAcknowledgePossession', 'server', True, True, (('P', 'Object', 'in'),)),  # 68
    ('PlayerController', 'function', 'ServerBlockPlayer', 'server', True, True, (('PlayerId', 'FUniqueNetIdRepl', 'in'),)),  # 69
    ('PlayerController', 'function', 'ServerCamera', 'server', True, True, (('NewMode', 'Name', 'in'),)),  # 70
    ('PlayerController', 'function', 'ServerChangeName', 'server', True, True, (('S', 'Str', 'in'),)),  # 71
    ('PlayerController', 'function', 'ServerCheckClientPossession', 'server', False, True, ()),  # 72
    ('PlayerController', 'function', 'ServerCheckClientPossessionReliable', 'server', True, True, ()),  # 73
    ('PlayerController', 'function', 'ServerExecRPC', 'server', True, True, (('Msg', 'Str', 'in'),)),  # 74
    ('PlayerController', 'function', 'ServerMutePlayer', 'server', True, True, (('PlayerId', 'FUniqueNetIdRepl', 'in'),)),  # 75
    ('PlayerController', 'function', 'ServerNotifyLoadedWorld', 'server', True, True, (('WorldPackageName', 'Name', 'in'),)),  # 76
    ('PlayerController', 'function', 'ServerPause', 'server', True, True, ()),  # 77
    ('PlayerController', 'function', 'ServerRestartPlayer', 'server', True, True, ()),  # 78
    ('PlayerController', 'function', 'ServerSendLatestAsyncPhysicsTimestamp', 'server', False, False, (('Timestamp', 'FAsyncPhysicsTimestamp', 'in'),)),  # 79
    ('PlayerController', 'function', 'ServerSetSpectatorLocation', 'server', False, True, (('NewLoc', 'FVector', 'in'), ('NewRot', 'FRotator', 'in'))),  # 80
    ('PlayerController', 'function', 'ServerSetSpectatorWaiting', 'server', True, True, (('bWaiting', 'Bool', 'in'),)),  # 81
    ('PlayerController', 'function', 'ServerShortTimeout', 'server', True, True, ()),  # 82
    ('PlayerController', 'function', 'ServerToggleAILogging', 'server', True, True, ()),  # 83
    ('PlayerController', 'function', 'ServerUnblockPlayer', 'server', True, True, (('PlayerId', 'FUniqueNetIdRepl', 'in'),)),  # 84
    ('PlayerController', 'function', 'ServerUnmutePlayer', 'server', True, True, (('PlayerId', 'FUniqueNetIdRepl', 'in'),)),  # 85
    ('PlayerController', 'function', 'ServerUpdateCamera', 'server', False, True, (('CamLoc', 'FVector_NetQuantize', 'in'), ('CamPitchAndYaw', 'Int', 'in'))),  # 86
    ('PlayerController', 'function', 'ServerUpdateLevelVisibility', 'server', True, True, (('LevelVisibility', 'FUpdateLevelVisibilityLevelInfo', 'in'),)),  # 87
    ('PlayerController', 'function', 'ServerUpdateMultipleLevelsVisibility', 'server', True, True, (('LevelVisibilities', 'Array<FUpdateLevelVisibilityLevelInfo>', 'in'),)),  # 88
    ('PlayerController', 'function', 'ServerVerifyViewTarget', 'server', True, True, ()),  # 89
    ('PlayerController', 'function', 'ServerViewNextPlayer', 'server', False, True, ()),  # 90
    ('PlayerController', 'function', 'ServerViewPrevPlayer', 'server', False, True, ()),  # 91
    ('PlayerController', 'function', 'ServerViewSelf', 'server', False, True, (('TransitionParams', 'FViewTargetTransitionParams', 'in'),)),  # 92
    ('AltaGamePlayerController', 'function', 'Client_AnimDebug_ReceiveState', 'client', True, False, (('EntityId', 'Int', 'in'), ('Blob', 'Array<Byte>', 'in'))),  # 93
    ('AltaGamePlayerController', 'function', 'Client_FSMLog_ReceiveEntities', 'client', True, False, (('EntityIds', 'Array<Int>', 'in'),)),  # 94
    ('AltaGamePlayerController', 'function', 'Client_FSMLog_ReceiveLines', 'client', True, False, (('EntityId', 'Int', 'in'), ('Blob', 'Array<Byte>', 'in'))),  # 95
    ('AltaGamePlayerController', 'function', 'ClientChatMessageRejected', 'client', True, False, (('ChannelName', 'Str', 'in'), ('RejectedMessage', 'Str', 'in'), ('ChannelType', 'Byte', 'in'), ('ReasonCode', 'Str', 'in'), ('PlayerFacingKey', 'Str', 'in'), ('NotAfter', 'Str', 'in'))),  # 96
    ('AltaGamePlayerController', 'function', 'ClientConsoleExecute', 'client', True, False, (('Command', 'Str', 'in'),)),  # 97
    ('AltaGamePlayerController', 'function', 'ClientConsoleMessage', 'client', True, False, (('Message', 'Str', 'in'),)),  # 98
    ('AltaGamePlayerController', 'function', 'ClientCopyToClipboard', 'client', True, False, (('Text', 'Str', 'in'),)),  # 99
    ('AltaGamePlayerController', 'function', 'ClientDiagnosticMessage', 'client', True, False, (('Message', 'Str', 'in'),)),  # 100
    ('AltaGamePlayerController', 'function', 'ClientDynamicHeightmapDigestLines', 'client', True, False, (('Lines', 'Array<Str>', 'in'),)),  # 101
    ('AltaGamePlayerController', 'function', 'ClientReceiveChatMessage', 'client', True, False, (('ChannelName', 'Str', 'in'), ('Message', 'Str', 'in'), ('SenderUserId', 'Str', 'in'), ('SenderDisplayName', 'Str', 'in'), ('ChannelType', 'Byte', 'in'))),  # 102
    ('AltaGamePlayerController', 'function', 'ClientReceiveMineConfigDump', 'client', True, False, (('MineId', 'FMineDeterminismMineId', 'in'), ('ServerMineJson', 'Str', 'in'))),  # 103
    ('AltaGamePlayerController', 'function', 'ClientReceiveMineDeterminismResult', 'client', True, False, (('Result', 'FMineDeterminismResult', 'in'),)),  # 104
    ('AltaGamePlayerController', 'function', 'ClientRequestDisconnect', 'client', True, False, (('UnderlyingType', 'Byte', 'in'), ('DisconnectReason', 'Enum', 'in'))),  # 105
    ('AltaGamePlayerController', 'function', 'ClientRequestDisconnectCustomReason', 'client', True, False, (('DSTextFieldId', 'Str', 'in'), ('DSTextStringKey', 'Str', 'in'))),  # 106
    ('AltaGamePlayerController', 'function', 'ClientSendGameParams', 'client', True, False, (('Params', 'FAltaWorldCreationParams', 'in'), ('DevelopmentLinkAddress', 'Str', 'in'), ('ServerAddressGuid', 'Str', 'in'), ('InAdminCapabilities', 'Byte', 'in'))),  # 107
    ('AltaGamePlayerController', 'function', 'ClientSetAdmin', 'client', True, False, (('InAdminCapabilities', 'Byte', 'in'),)),  # 108
    ('AltaGamePlayerController', 'function', 'Server_AnimDebug_SetWatch', 'server', True, False, (('EntityId', 'Int', 'in'), ('bActive', 'Bool', 'in'), ('bWantInstructions', 'Bool', 'in'), ('bWantTransitions', 'Bool', 'in'))),  # 109
    ('AltaGamePlayerController', 'function', 'Server_DSHistory_Disconnect', 'server', True, False, ()),  # 110
    ('AltaGamePlayerController', 'function', 'Server_DSHistory_OnNavigation', 'server', True, False, (('Generation', 'Int', 'in'), ('EntityId', 'Int', 'in'), ('InstanceId', 'Int', 'in'), ('Frame', 'Int', 'in'), ('bPaused', 'Bool', 'in'))),  # 111
    ('AltaGamePlayerController', 'function', 'Server_DSHistory_SetAssetForced', 'server', True, False, (('Asset', 'UInt64', 'in'), ('bForced', 'Bool', 'in'))),  # 112
    ('AltaGamePlayerController', 'function', 'Server_DSHistory_SetEntityForced', 'server', True, False, (('EntityId', 'Int', 'in'), ('bForced', 'Bool', 'in'))),  # 113
    ('AltaGamePlayerController', 'function', 'Server_FSMLog_JumpToNode', 'server', True, False, (('EntityId', 'Int', 'in'), ('InstanceId', 'Int', 'in'), ('NodeIndex', 'Int', 'in'), ('Frame', 'Int', 'in'))),  # 114
    ('AltaGamePlayerController', 'function', 'Server_FSMLog_SetWatch', 'server', True, False, (('EntityId', 'Int', 'in'), ('bActive', 'Bool', 'in'))),  # 115
    ('AltaGamePlayerController', 'function', 'Server_SetDebugSelection', 'server', True, False, (('TargetEntityIds', 'Array<Int>', 'in'),)),  # 116
    ('AltaGamePlayerController', 'function', 'ServerBegunPlay', 'server', True, False, (('InAltaUserNameOverride', 'Str', 'in'), ('InAltaCharacterNameOverride', 'Str', 'in'), ('InNetIdDictionaryHash', 'UInt32', 'in'), ('ClientMessageAddress', 'Str', 'in'), ('InSessionStructJson', 'Str', 'in'), ('bInObserver', 'Bool', 'in'))),  # 117
    ('AltaGamePlayerController', 'function', 'ServerClearRemoteControlFollow', 'server', True, False, (('bOrient', 'Bool', 'in'), ('bAttach', 'Bool', 'in'))),  # 118
    ('AltaGamePlayerController', 'function', 'ServerDumpCurrentMine', 'server', True, False, ()),  # 119
    ('AltaGamePlayerController', 'function', 'ServerDumpCurrentMineAtLocation', 'server', True, False, (('Location', 'FVector3f', 'in'),)),  # 120
    ('AltaGamePlayerController', 'function', 'ServerDumpECSStats', 'server', True, False, ()),  # 121
    ('AltaGamePlayerController', 'function', 'ServerDumpMiningStats', 'server', True, False, (('bTotals', 'Bool', 'in'),)),  # 122
    ('AltaGamePlayerController', 'function', 'ServerDumpNetworkStats', 'server', True, False, (('bReset', 'Bool', 'in'),)),  # 123
    ('AltaGamePlayerController', 'function', 'ServerDumpWorldState', 'server', True, False, ()),  # 124
    ('AltaGamePlayerController', 'function', 'ServerDynamicHeightmapDigest', 'server', True, False, (('RadiusM', 'Float', 'in'), ('CenterWS', 'FVector2f', 'in'))),  # 125
    ('AltaGamePlayerController', 'function', 'ServerEnableMineDeterminismValidation', 'server', True, False, (('bEnable', 'Bool', 'in'),)),  # 126
    ('AltaGamePlayerController', 'function', 'ServerGetAwakeBodies', 'server', True, False, ()),  # 127
    ('AltaGamePlayerController', 'function', 'ServerGetPhysicsCounters', 'server', True, False, ()),  # 128
    ('AltaGamePlayerController', 'function', 'ServerGetReticleHit', 'server', True, False, (('RayStart', 'FVector3f', 'in'), ('RayEnd', 'FVector3f', 'in'))),  # 129
    ('AltaGamePlayerController', 'function', 'ServerGetTopBodySetups', 'server', True, False, (('TopN', 'Int', 'in'),)),  # 130
    ('AltaGamePlayerController', 'function', 'ServerPlayerWorldReady', 'server', True, False, (('Settings', 'Array<FAltaDeclareScriptSettingSavedValueCompressed>', 'in'),)),  # 131
    ('AltaGamePlayerController', 'function', 'ServerRemoteControlFollow', 'server', True, False, (('TargetEntity', 'Int', 'in'), ('SocketPath', 'Str', 'in'), ('LocationOffset', 'FVector3f', 'in'), ('RotationOffset', 'FRotator3f', 'in'), ('bSetOrient', 'Bool', 'in'), ('bOrient', 'Bool', 'in'), ('bSetAttach', 'Bool', 'in'), ('bAttach', 'Bool', 'in'))),  # 132
    ('AltaGamePlayerController', 'function', 'ServerRemoteControlTeleportRelative', 'server', True, False, (('RelativeToEntity', 'Int', 'in'), ('Offset', 'FVector3f', 'in'), ('bOffsetInTargetFrame', 'Bool', 'in'), ('bFaceTarget', 'Bool', 'in'))),  # 133
    ('AltaGamePlayerController', 'function', 'ServerRequestMineConfigDump', 'server', True, False, (('MineId', 'FMineDeterminismMineId', 'in'), ('Location', 'FVector3f', 'in'))),  # 134
    ('AltaGamePlayerController', 'function', 'ServerRunSyncedAutoInput', 'server', True, False, (('Input', 'Str', 'in'),)),  # 135
    ('AltaGamePlayerController', 'function', 'ServerSavePersistence', 'server', True, False, (('FileName', 'Str', 'in'),)),  # 136
    ('AltaGamePlayerController', 'function', 'ServerSaveSpatialHistoryTree', 'server', True, False, ()),  # 137
    ('AltaGamePlayerController', 'function', 'ServerScriptConsoleCommandExec', 'server', True, False, (('Cmd', 'Str', 'in'), ('CameraLoc', 'FVector', 'in'), ('CameraDir', 'FVector', 'in'))),  # 138
    ('AltaGamePlayerController', 'function', 'ServerScriptSlashCommandExec', 'server', True, False, (('Cmd', 'Str', 'in'),)),  # 139
    ('AltaGamePlayerController', 'function', 'ServerSendChatMessage', 'server', True, True, (('ChannelName', 'Str', 'in'), ('Message', 'Str', 'in'))),  # 140
    ('AltaGamePlayerController', 'function', 'ServerSendWhisper', 'server', True, True, (('TargetUserId', 'Str', 'in'), ('Message', 'Str', 'in'))),  # 141
    ('AltaGamePlayerController', 'function', 'ServerSetDeclareScriptSettings', 'server', True, False, (('Settings', 'Array<FAltaDeclareScriptSettingSavedValueCompressed>', 'in'),)),  # 142
    ('AltaGamePlayerController', 'function', 'ServerSetRemoteControlHold', 'server', True, False, (('ButtonIndices', 'Array<Int>', 'in'), ('bSettleOnRelease', 'Bool', 'in'))),  # 143
    ('AltaGamePlayerController', 'function', 'ServerSetSessionStruct', 'server', True, False, (('InSessionStructJson', 'Str', 'in'),)),  # 144
    ('AltaGamePlayerController', 'function', 'ServerTeleport', 'server', True, False, (('TargetPosition', 'FVector', 'in'), ('SetYaw', 'Bool', 'in'), ('Yaw', 'Float', 'in'), ('SetPitch', 'Bool', 'in'), ('Pitch', 'Float', 'in'))),  # 145
)


NATIVE_FIELD_COUNT = len(FIELDS)                 # 146: indices 0..145


class Field:
    __slots__ = ("index", "owner", "kind", "name", "kind_info", "reliable", "validate", "params")

    def __init__(self, index, owner, kind, name, kind_info, reliable, validate, params):
        self.index, self.owner, self.kind, self.name = index, owner, kind, name
        self.kind_info, self.reliable, self.validate, self.params = kind_info, reliable, validate, params

    @property
    def direction(self) -> str | None:
        return self.kind_info if self.kind == "function" else None

    def __repr__(self) -> str:
        return f"Field({self.index}, {self.owner}.{self.name}, {self.kind_info})"


TABLE = tuple(Field(i, *f) for i, f in enumerate(FIELDS))
BY_NAME = {f.name: f for f in TABLE}
RPCS = {f.index: f.name for f in TABLE if f.kind == "function"}


def index_of(name: str) -> int:
    return BY_NAME[name].index


def name_of(index: int) -> str:
    if 0 <= index < len(TABLE):
        return TABLE[index].name
    return f"field #{index} (beyond the native table: Blueprint field, UNKNOWN)"


# --- width of the RepIndex on the wire ----------------------------------------
# The engine writes RepIndex with SerializeInt(index, Max), Max = field count + 1
# (INFERRED, stock UE 5.6 WriteFieldHeaderAndPayload). The exact Max depends on
# how many net fields the Blueprint class adds, which is UNKNOWN. CAPTURED
# bounds: index 80 arrived in 7 bits (so Max <= 208) and 138 in 8 bits
# (Max > 138). Native-only Max is 147.
#
# With SerializeInt's early stop, an index below 128 is 7 bits only if
# index + 128 >= Max. So for Max = 147 indices 0..18 take 8 bits. That matters
# for server -> client calls with low numbers (ClientSetLocation 12,
# ClientSetRotation 13, ClientAckTimeDilation 16...): use rep_index_bits(), not a fixed 7.
NATIVE_MAX = NATIVE_FIELD_COUNT + 1


def rep_index_bits(index: int, max_value: int = NATIVE_MAX) -> int:
    """Bits SerializeInt(index, max_value) uses (LSB first, early stop)."""
    bits, value, mask = 0, 0, 1
    while value + mask < max_value:
        if index & mask:
            value += mask
        mask <<= 1
        bits += 1
    return bits


# --- the player controller's 32 extra spawn bits -------------------------------
# READ 2026-12-21: these bits are NOT an Alta addition. They are stock UE 5.6
# APlayerController::OnActorChannelOpen (vtable slot 145, 0x144c479e0; the Alta
# class does not override it). It sets bIsLocalPlayerController, reads
# NetPlayerIndex (uint8, field +0x4c4) and then, when the bunch's engine
# network version is >= 41 (cmp eax,0x29), reads a uint32 into +0x738, which
# the reflection table names ClientHandshakeId (UInt32, not replicated).
# The writer side is slot 147, 0x144c48650 (OnSerializeNewActor):
# NetPlayerIndex then the 4 bytes at +0x738.
# Nothing else in the channel-open path reads the value. The only other users
# found are server-side: they parse "HandshakeId=" from a join URL (0x144fb2210,
# log "Connection %s received an invalid client handshake id."), for seamless
# travel. Sending 0 ("no handshake id") is what the stock engine does on a first
# join (INFERRED), and the game accepts it (CAPTURED 2026-12-21).
CLIENT_HANDSHAKE_ID_BITS = 32
CLIENT_HANDSHAKE_ID_MIN_ENGINE_NET_VERSION = 41

# --- ServerPlayerWorldReady (client -> server, index 131) ----------------------
# READ: param Settings = TArray<FAltaDeclareScriptSettingSavedValueCompressed>.
# The struct is 32 bytes, StructFlags 0x201 (no native NetSerialize), members by offset:
#   +0 FDSAssetSetting uint64, +8 Type EAltaDeclareScriptSettingSavedValueType
#   (Number 0, Bool 1, Enum 2), +12 NumberVal float, +16 BoolVal bool,
#   +24 FDSAssetEnumVal uint64.
# The client sends it from 0x145ff39a0, which the world-generation job 148cada20
# calls once generation is done. That function gathers the settings (0x145feedc0),
# sends the RPC, then carries on with local work. It waits for no reply.
# The client's own ServerPlayerWorldReady_Implementation is an empty stub
# (vtable +0x1158 -> 0x14152bdb0 "ret"): the server logic is not in this
# executable.
# Wire form, INFERRED (stock RPC layout): one "sent" bit, a uint16 element count,
# then per element in member order: uint64, the enum in ENUM_BITS bits, float,
# 1 bool bit, uint64. ENUM_BITS = ceil(log2(max enum value 3)) = 2 (INFERRED).
SETTING_TYPES = {0: "Number", 1: "Bool", 2: "Enum"}
SETTING_ENUM_BITS = 2


def read_player_world_ready(params: bytes, param_bits: int, enum_bits: int = SETTING_ENUM_BITS):
    """Decode ServerPlayerWorldReady parameters into a list of dicts.
    Raises ValueError if the bits do not add up (then the INFERRED layout is wrong)."""
    import struct as _s
    from .bitio import BitReader
    r = BitReader(params, param_bits)
    out = []
    if param_bits == 0:
        return out
    if r.read_bit():
        count = r.read_bits(16)
        for _ in range(count):
            asset = r.read_bits(32) | (r.read_bits(32) << 32)
            kind = r.read_bits(enum_bits)
            number = _s.unpack("<f", _s.pack("<I", r.read_bits(32)))[0]
            flag = bool(r.read_bit())
            enum_val = r.read_bits(32) | (r.read_bits(32) << 32)
            out.append({"asset_hash_len": len(f"{asset:x}"), "type": SETTING_TYPES.get(kind, kind),
                        "number": number, "bool": flag, "enum_len": len(f"{enum_val:x}")})
    if r.bits_left:
        raise ValueError(f"ServerPlayerWorldReady: {r.bits_left} bits left over")
    return out


def build_player_world_ready(settings: list[tuple[int, int, float, bool, int]],
                             enum_bits: int = SETTING_ENUM_BITS) -> tuple[bytes, int]:
    """Inverse of read_player_world_ready, for tests and replays.
    settings: (asset u64, type, number, bool, enum u64)."""
    import struct as _s
    from .bitio import BitWriter
    w = BitWriter()
    w.write_bit(1)
    w.write_bits(len(settings), 16)
    for asset, kind, number, flag, enum_val in settings:
        w.write_bits(asset & 0xFFFFFFFF, 32); w.write_bits(asset >> 32, 32)
        w.write_bits(kind, enum_bits)
        w.write_bits(_s.unpack("<I", _s.pack("<f", number))[0], 32)
        w.write_bit(1 if flag else 0)
        w.write_bits(enum_val & 0xFFFFFFFF, 32); w.write_bits(enum_val >> 32, 32)
    return w.to_bytes(), w.num_bits


if __name__ == "__main__":
    import sys
    want = sys.argv[1:]
    for f in TABLE:
        if want and f.name not in want and str(f.index) not in want:
            continue
        extra = "" if f.kind == "property" else (" reliable" if f.reliable else "") + \
            "  (" + ", ".join(f"{n}: {t}" for n, t, _ in f.params) + ")"
        print(f"{f.index:4} {f.owner:26} {f.kind_info:9} {f.name}{extra}")
