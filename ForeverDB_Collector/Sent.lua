-- Receipts from the sync tool (sync-recordings.ps1 -ClearAfterSend): which batch of DBCollectorData
-- reached ForeverDB. The collector clears a batch it finds here at the next login. The tool rewrites
-- this file; an addon update resets it, which only means that batch is kept until the next sync.
DBCollectorSent = {}
-- Bug reports that reached the server: { [report id] = ticket number }
DBCollectorBugsSent = {}
