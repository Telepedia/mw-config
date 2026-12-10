<?php

wfLoadExtensions( [
	'AWS',
	'Cloudflare',
	'ConfirmEdit',
	'ConfirmEdit/Turnstile',
	// Disabled for 1.47 update ugh
	//'GTag',
	'TelepediaAds',
	'ProtectSite',
	'CheckUser',
	'Nuke',
	'Scribunto',
	'AbuseFilter',
	'TelepediaMagic',
	'SpamBlacklist',
	// Disable for now, this adds approx 200ms latency to an edit constructing an IPSet
	//'StopForumSpam',
	'OAuth',
	'GlobalPermissions',
	'GlobalBlocking',
	'UserProfileV2',
	// 'UAM',
	'Sentinel',
	'TelepediaCore',
	'ConfigCentre',
	'ToastNotifications',
	'SitemapOnTheFly',
	'MissingWiki',
	'CreateWiki',
	'GlobalPreferences',
	'RequestToBeForgotten'
] );

wfLoadExtension( 'Parsoid', "$IP/vendor/wikimedia/parsoid/extension.json" );