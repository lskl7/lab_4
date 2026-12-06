from dataclasses import dataclass


class CityGuideError(Exception):
    pass


class ValidationError(CityGuideError):
    pass


class ProviderError(CityGuideError):
    pass










