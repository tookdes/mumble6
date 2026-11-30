#import <Foundation/Foundation.h>
#import <MumbleKit/MKConnection.h>
#import <MumbleKit/MKCertificate.h>

// Exercises the real MumbleKit thread and trust callback. No authentication or
// voice is sent, and no certificate trust decision is written to the app.
@interface TLSSmoke : NSObject <MKConnectionDelegate> {
@public
    BOOL done;
    BOOL success;
    MKConnection *connection;
    NSString *fingerprint;
}
@end

@implementation TLSSmoke
- (void) connection:(MKConnection *)conn trustFailureInCertificateChain:(NSArray *)chain {
    NSLog(@"SMOKE certificate confirmation callback: %lu certificates", (unsigned long)[chain count]);
    if ([chain count] == 0 || fingerprint) {
        done = YES;
        return;
    }
    fingerprint = [[[chain objectAtIndex:0] hexDigest] copy];
    [conn setIgnoreSSLVerification:YES];
    [conn reconnect];
}
- (void) connectionOpened:(MKConnection *)conn {
    NSArray *chain = [conn peerCertificates];
    NSString *current = [chain count] ? [[chain objectAtIndex:0] hexDigest] : nil;
    success = fingerprint && [fingerprint isEqualToString:current];
    NSLog(@"SMOKE handshake after confirmation; same certificate=%d; no authentication sent", success);
    done = YES;
}
- (void) connection:(MKConnection *)conn unableToConnectWithError:(NSError *)error {
    NSLog(@"SMOKE unable to connect: %@", error);
    done = YES;
}
- (void) connection:(MKConnection *)conn closedWithError:(NSError *)error {
    NSLog(@"SMOKE closed: %@", error);
    done = YES;
}
@end

int main(int argc, char **argv) {
    @autoreleasepool {
        if (argc != 3) return 2;
        TLSSmoke *test = [TLSSmoke new];
        test->connection = [MKConnection new];
        [test->connection setDelegate:test];
        [test->connection connectToHost:[NSString stringWithUTF8String:argv[1]] port:atoi(argv[2])];
        NSDate *deadline = [NSDate dateWithTimeIntervalSinceNow:20];
        while (!test->done && [deadline timeIntervalSinceNow] > 0) {
            [[NSRunLoop currentRunLoop] runMode:NSDefaultRunLoopMode beforeDate:deadline];
        }
        [test->connection setDelegate:nil];
        [test->connection disconnect];
        return test->success ? 0 : 1;
    }
}
