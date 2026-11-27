"""
scrapLog's exit codes, set in one place so that batch scripts can tell the cases apart.

    0  EXIT_OK          the network files were written
    1  EXIT_ERROR       an error: invalid options, unreadable input, failed export, ...
    2                   argparse's own code for an invalid command line
    3  EXIT_NO_NETWORK  the input gives no network: no commit with files is left after
                        parsing and filtering (an empty log, every file filtered out,
                        every author left out), or the commits give no co-edits.
                        Nothing is wrong with the run; there is simply no tie to write.
"""

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_NO_NETWORK = 3

NO_NETWORK_MESSAGE = "The input did not led to the creation of a valid network"
