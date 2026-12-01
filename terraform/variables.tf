variable "region" {
  description = "AWS region."
  type        = string
  default     = "ap-south-1"
}

variable "name" {
  description = "Prefix for resource names."
  type        = string
  default     = "market-dashboard"
}

variable "allowed_cidr" {
  description = "The only address range allowed to open the dashboard, e.g. your public IP as 203.0.113.7/32."
  type        = string

  validation {
    condition     = can(cidrhost(var.allowed_cidr, 0)) && !endswith(var.allowed_cidr, "/0")
    error_message = "allowed_cidr must be a valid CIDR block and must not open the dashboard to everyone (/0)."
  }
}

variable "image_tag" {
  description = "Tag of the image pushed to ECR. Tags cannot be overwritten, so use a new one per release."
  type        = string
  default     = "v1"
}

variable "desired_count" {
  description = "Number of web tasks. Use 0 until the image is pushed."
  type        = number
  default     = 1
}

variable "deletion_protection" {
  description = "Blocks accidental deletion of the database and load balancer. Set to false before terraform destroy."
  type        = bool
  default     = true
}
