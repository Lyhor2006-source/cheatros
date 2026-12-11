# Python 3, ROS Hariki iOS v155 client, iOS arm64, proprietary engine.
"""Package the measured original v155 IPA with a freshly built UI dylib."""
import package_v148_spoofer

# The v155 package retains the same measured client load-command layout.
package_v148_spoofer.SOURCE_SHA256 = "ccea301f705169f115a738e7687779631ac699d95fdc71c7900210274382d690"

if __name__ == "__main__":
    package_v148_spoofer.main()
