// The window on a Mac: a WKWebView, and the menus that a Mac needs for copy and paste.
//
// This file may be distributed under the terms of the GNU GPLv3 license.
#import <Cocoa/Cocoa.h>
#import <WebKit/WebKit.h>

extern int goMayClose(void);
extern void goWindowGone(void);

@interface Setup : NSObject <NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate>
@property(strong) NSWindow *window;
@property(strong) WKWebView *view;
@property(strong) id<NSObject> awake;
@property BOOL gone;
- (void)end;
@end

static Setup *setup;

@implementation Setup
- (void)end {
	if (self.gone) return;
	self.gone = YES;
	[self.window orderOut:nil];
	goWindowGone();
}
- (BOOL)windowShouldClose:(NSWindow *)window {
	if (goMayClose()) [self end];
	return NO;
}
- (NSApplicationTerminateReply)applicationShouldTerminate:(NSApplication *)app {
	if (goMayClose()) [self end];
	return NSTerminateCancel;     // the Go program ends itself, after it has tidied up on the printer
}
- (BOOL)applicationShouldHandleReopen:(NSApplication *)app hasVisibleWindows:(BOOL)some {
	[self.window makeKeyAndOrderFront:nil];
	return YES;
}
// The web part of the window can stop on a Mac with little memory. The page then shows the running job again
- (void)webViewWebContentProcessDidTerminate:(WKWebView *)view { [view reload]; }
@end

static NSMenuItem *item(NSMenu *menu, NSString *title, SEL action, NSString *key) {
	return [menu addItemWithTitle:title action:action keyEquivalent:key];
}

static void menus(NSString *title) {
	NSMenu *bar = [NSMenu new], *app = [NSMenu new], *edit = [[NSMenu alloc] initWithTitle:@"Edit"], *window = [[NSMenu alloc] initWithTitle:@"Window"];
	item(app, [@"About " stringByAppendingString:title], @selector(orderFrontStandardAboutPanel:), @"");
	[app addItem:NSMenuItem.separatorItem];
	item(app, [@"Hide " stringByAppendingString:title], @selector(hide:), @"h");
	item(app, [@"Quit " stringByAppendingString:title], @selector(terminate:), @"q");
	item(edit, @"Undo", @selector(undo:), @"z");
	item(edit, @"Cut", @selector(cut:), @"x");
	item(edit, @"Copy", @selector(copy:), @"c");
	item(edit, @"Paste", @selector(paste:), @"v");
	item(edit, @"Select All", @selector(selectAll:), @"a");
	item(window, @"Close", @selector(performClose:), @"w");
	item(window, @"Minimise", @selector(performMiniaturize:), @"m");
	for (NSMenu *m in @[ app, edit, window ]) [bar addItemWithTitle:@"" action:nil keyEquivalent:@""].submenu = m;
	NSApp.mainMenu = bar;
}

void showWindow(const char *address, const char *title, int width, int height) {
	@autoreleasepool {
		[NSApplication sharedApplication];
		setup = [Setup new];
		NSApp.delegate = setup;
		NSApp.appearance = [NSAppearance appearanceNamed:NSAppearanceNameDarkAqua];
		[NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
		menus(@(title));

		NSWindow *w = [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, width, height)
			styleMask:NSWindowStyleMaskTitled | NSWindowStyleMaskClosable | NSWindowStyleMaskMiniaturizable | NSWindowStyleMaskResizable | NSWindowStyleMaskFullSizeContentView
			backing:NSBackingStoreBuffered defer:NO];
		w.title = @(title);
		w.titlebarAppearsTransparent = YES;
		w.titleVisibility = NSWindowTitleHidden;
		w.backgroundColor = [NSColor colorWithSRGBRed:0x14 / 255. green:0x17 / 255. blue:0x1a / 255. alpha:1];
		w.releasedWhenClosed = NO;
		w.minSize = NSMakeSize(720, 520);
		w.delegate = setup;
		setup.window = w;

		WKWebViewConfiguration *how = [WKWebViewConfiguration new];
		how.websiteDataStore = WKWebsiteDataStore.nonPersistentDataStore;     // leaves nothing on the disk
		WKWebView *v = [[WKWebView alloc] initWithFrame:w.contentView.bounds configuration:how];
		v.autoresizingMask = NSViewWidthSizable | NSViewHeightSizable;
		v.navigationDelegate = setup;
		if (@available(macOS 12.0, *)) v.underPageBackgroundColor = w.backgroundColor;
		[w.contentView addSubview:v];
		setup.view = v;
		[v loadRequest:[NSURLRequest requestWithURL:[NSURL URLWithString:@(address)]]];

		// Don't let the Mac slow the program down behind other windows
		setup.awake = [NSProcessInfo.processInfo beginActivityWithOptions:NSActivityUserInitiatedAllowingIdleSystemSleep reason:@"Installs the upgrades on the printer"];
		[w center];
		[w makeKeyAndOrderFront:nil];
		[w makeFirstResponder:v];
		[NSApp activateIgnoringOtherApps:YES];
		[NSApp run];
	}
}

void endWindow(void) {
	dispatch_async(dispatch_get_main_queue(), ^{ [setup end]; });
}
