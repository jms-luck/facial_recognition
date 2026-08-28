"""Constant-velocity Kalman filter over an 8-dim state
(cx, cy, aspect_ratio, height, vcx, vcy, vaspect, vheight), the standard
SORT/ByteTrack motion model. Predicts where a track should be next frame so
association can survive brief occlusion or a missed detection.
"""
import numpy as np

STD_WEIGHT_POSITION = 1.0 / 20
STD_WEIGHT_VELOCITY = 1.0 / 160


class KalmanFilter:
    def __init__(self):
        ndim, dt = 4, 1.0
        self._motion_mat = np.eye(2 * ndim, 2 * ndim)
        for i in range(ndim):
            self._motion_mat[i, ndim + i] = dt
        self._update_mat = np.eye(ndim, 2 * ndim)

    def initiate(self, measurement: np.ndarray):
        mean_pos = measurement
        mean_vel = np.zeros_like(mean_pos)
        mean = np.r_[mean_pos, mean_vel]

        std = [
            2 * STD_WEIGHT_POSITION * measurement[3], 2 * STD_WEIGHT_POSITION * measurement[3], 1e-2,
            2 * STD_WEIGHT_POSITION * measurement[3],
            10 * STD_WEIGHT_VELOCITY * measurement[3], 10 * STD_WEIGHT_VELOCITY * measurement[3], 1e-5,
            10 * STD_WEIGHT_VELOCITY * measurement[3],
        ]
        covariance = np.diag(np.square(std))
        return mean, covariance

    def predict(self, mean: np.ndarray, covariance: np.ndarray):
        std_pos = [
            STD_WEIGHT_POSITION * mean[3], STD_WEIGHT_POSITION * mean[3], 1e-2, STD_WEIGHT_POSITION * mean[3],
        ]
        std_vel = [
            STD_WEIGHT_VELOCITY * mean[3], STD_WEIGHT_VELOCITY * mean[3], 1e-5, STD_WEIGHT_VELOCITY * mean[3],
        ]
        motion_cov = np.diag(np.square(np.r_[std_pos, std_vel]))

        mean = self._motion_mat @ mean
        covariance = self._motion_mat @ covariance @ self._motion_mat.T + motion_cov
        return mean, covariance

    def project(self, mean: np.ndarray, covariance: np.ndarray):
        std = [
            STD_WEIGHT_POSITION * mean[3], STD_WEIGHT_POSITION * mean[3], 1e-1, STD_WEIGHT_POSITION * mean[3],
        ]
        innovation_cov = np.diag(np.square(std))
        mean = self._update_mat @ mean
        covariance = self._update_mat @ covariance @ self._update_mat.T
        return mean, covariance + innovation_cov

    def update(self, mean: np.ndarray, covariance: np.ndarray, measurement: np.ndarray):
        projected_mean, projected_cov = self.project(mean, covariance)

        chol_factor = np.linalg.cholesky(projected_cov)
        kalman_gain = np.linalg.solve(
            chol_factor.T,
            np.linalg.solve(chol_factor, (covariance @ self._update_mat.T).T),
        ).T

        innovation = measurement - projected_mean
        new_mean = mean + innovation @ kalman_gain.T
        new_covariance = covariance - kalman_gain @ projected_cov @ kalman_gain.T
        return new_mean, new_covariance
