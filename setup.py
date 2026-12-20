# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Project=genasis
# AI-NOTICE:Modification=Correct local product and installer wording
from setuptools import find_packages, setup

setup(
    name='scale_build',
    description='A build framework for geNASis',
    packages=find_packages(),
    include_package_data=True,
    license='BSD',
    platforms='any',
    install_requires=[
        'coloredlogs',
        'toposort',
        'requests',
        'pyyaml'
    ],
    entry_points={
        'console_scripts': [
            'scale_build = scale_build.main:main',
        ],
    },
    scripts=[
        'scripts/parse_deps.pl',
    ]
)
